import os
import asyncio
import json
import logging
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi import WebSocket, WebSocketDisconnect
from jose import JWTError, jwt
from pydantic import BaseModel, Field
from db.client import database
from jobs import JobRequest  # <-- the canonical type
from job_queue import JobQueue
from routers.auth import get_current_user, User, SECRET_KEY, ALGORITHM
from s3_client import S3Client

router = APIRouter()
logger = logging.getLogger(__name__)


queue = JobQueue()
s3 = S3Client()

# Job types the worker can actually process (see worker.handle). The rest exist
# in the schema but would only fail in the worker, so reject them up front.
SUPPORTED_JOB_TYPES = {"trim", "video_quality", "image_resize", "format_converter", "extract_audio"}

# Internal ZIP jobs share the jobs table but are not a user job
INTERNAL_JOB_TYPE = "bundle"


class BatchRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    jobs: list[JobRequest] = Field(min_length=1, max_length=160)


def validate_submission(job: JobRequest, user_id: str) -> None:
    if job.type not in SUPPORTED_JOB_TYPES:
        raise HTTPException(status_code=400, detail=f"'{job.type}' jobs aren't supported yet")
    if not job.file_url.startswith(f"uploads/{user_id}/"):
        raise HTTPException(status_code=403, detail="file_url must be one of your own uploads")


def enqueue_job(job: JobRequest, job_id: str, user_id: str) -> None:
    payload = {"job_id": job_id, "user_id": user_id, **job.model_dump()}
    queue.send(payload)


@router.post("/task-batches")
def create_batch(batch: BatchRequest, current_user: User = Depends(get_current_user)):
    # Validate every operation before writing or enqueueing any of them.
    for job in batch.jobs:
        validate_submission(job, current_user.id)
    batch_id = str(uuid4())
    rows = [
        {
            "id": str(uuid4()), "user_id": current_user.id,
            "job_type": job.type, "input_key": job.file_url,
            "batch_id": batch_id, "batch_name": batch.name,
        }
        for job in batch.jobs
    ]
    # One database insert saves the complete membership before workers start.
    database.table("jobs").insert(rows).execute()
    failures = 0
    for row, job in zip(rows, batch.jobs):
        try:
            enqueue_job(job, row["id"], current_user.id)
        except Exception:
            logger.exception("Failed to enqueue batch job %s", row["id"])
            database.table("jobs").update({"status": "failed"}).eq("id", row["id"]).execute()
            failures += 1
    return {"batch_id": batch_id, "task_ids": [row["id"] for row in rows], "failed_count": failures}


@router.websocket("/ws/tasks")
async def task_updates(websocket: WebSocket):
    """Push the authenticated user's task state to the browser.

    The worker remains private and continues consuming SQS. This endpoint only
    observes Supabase job rows and sends a new snapshot when status/output data
    changes; the browser never talks to SQS or EC2 worker internals.
    """
    await websocket.accept()
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401)
        return

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id or not payload.get("username"):
            raise JWTError("missing claims")
    except JWTError:
        await websocket.close(code=4401)
        return

    previous = None
    retry_delay = 2
    try:
        while True:
            try:
                response = await asyncio.to_thread(
                    lambda: database.table("jobs")
                    .select("*")
                    .eq("user_id", user_id)
                    .execute()
                )
                retry_delay = 2
            except Exception:
                # Supabase/HTTPX can occasionally reset a long-lived request.
                # Keep the browser connection alive and retry instead of
                # terminating the WebSocket task with an unhandled traceback.
                logger.warning(
                    "Temporary task-status read failure; retrying in %ss",
                    retry_delay,
                    exc_info=True,
                )
                await asyncio.sleep(retry_delay)
                retry_delay = min(retry_delay * 2, 30)
                continue

            tasks = response.data
            snapshot = json.dumps(tasks, sort_keys=True, default=str)
            if snapshot != previous:
                await websocket.send_json({"type": "tasks", "tasks": tasks})
                previous = snapshot
            await asyncio.sleep(4)
    except WebSocketDisconnect:
        return

@router.post("/tasks")
async def create_task(job: JobRequest, current_user: User = Depends(get_current_user)):
    user_id = current_user.id
    # file_url is client-supplied: only allow keys from this user's own uploads,
    # otherwise they could process (and, via DELETE, remove) other users' files.
    validate_submission(job, user_id)
    response = (
        database.table("jobs")
        .insert(
            {
                "job_type": job.type,  # <-- map: model.type    -> column job_type
                "input_key": job.file_url,  # <-- map: model.file_url -> column input_key, file_url should be the s3 key to original file
                "user_id" : user_id
            }
        )
        .execute()
    )
    job_id = response.data[0]["id"]

    enqueue_job(job, job_id, user_id)
    return {"message": "Task created successfully", "task_id": job_id}

@router.post("/upload")
async def upload_file(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    user_id = current_user.id
    file_key = s3.upload_stream(user_id, file.filename, file.file, file.content_type)
    return {"file_key": file_key}

#user uploads file -> call /upload to upload file to s3 and get key -> call /tasks with key to finish processing and upload info to db

@router.get("/tasks")
async def get_all_tasks(current_user : User = Depends(get_current_user)):
    response = (
        database.table("jobs")
        .select("*")
        .eq("user_id", current_user.id)
        .neq("job_type", INTERNAL_JOB_TYPE)
        .execute()
    )
    return {"tasks": response.data}


@router.get("/tasks/{task_id}")
async def get_task(task_id: str, current_user : User = Depends(get_current_user)):
    response = (
        database.table("jobs")
        .select("*")
        .eq("id", task_id)
        .eq("user_id", current_user.id)
        .neq("job_type", INTERNAL_JOB_TYPE)
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=404, detail="Task not found")
    else:
        return {"task": response.data[0]}


@router.get("/tasks/{task_id}/result")
async def get_task_result(task_id: str, current_user : User = Depends(get_current_user)):
    response = (
        database.table("jobs")
        .select("output_key")
        .eq("id", task_id)
        .eq("user_id", current_user.id)
        .neq("job_type", INTERNAL_JOB_TYPE)
        .eq("progress", 100)
        .execute()
    )

    if not response.data or not response.data[0]["output_key"]:
        raise HTTPException(status_code=404, detail="File not ready yet")
    else:
        url = s3.get_output_url(response.data[0]["output_key"])
        return {"output_file_url": url}


@router.get("/tasks/{task_id}/files")
async def get_task_files(task_id: str, current_user : User = Depends(get_current_user)):
    # Presigned links so the frontend can preview the original upload and, once done, the output.
    response = (
        database.table("jobs")
        .select("input_key, output_key, status")
        .eq("id", task_id)
        .eq("user_id", current_user.id)
        .neq("job_type", INTERNAL_JOB_TYPE)
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=404, detail="Task not found")
    job = response.data[0]
    output_ready = job["status"] == "done" and job["output_key"]
    return {
        "input_url": s3.get_output_url(job["input_key"], expires_in=3600),
        "output_url": s3.get_output_url(job["output_key"], expires_in=3600) if output_ready else None,
    }


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: str, current_user : User = Depends(get_current_user)):
    response = (
        database.table("jobs")
        .delete()
        .eq("id", task_id)
        .eq("user_id", current_user.id)
        .neq("job_type", INTERNAL_JOB_TYPE)
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=404, detail="Task not found")
    else:
        job = response.data[0]
        # Recipe batches may submit several jobs against one uploaded source.
        # Keep that source until its last referencing job is removed.
        remaining = (
            database.table("jobs")
            .select("id")
            .eq("input_key", job["input_key"])
            .eq("user_id", current_user.id)
            .execute()
        )
        if not remaining.data:
            s3.delete_object(job["input_key"])
        if job["output_key"]:
            s3.delete_object(job["output_key"])
        return {"message": "Task deleted successfully"}

