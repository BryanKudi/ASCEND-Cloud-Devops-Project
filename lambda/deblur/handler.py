import json
import mimetypes
import os
import urllib.error
import urllib.request

import boto3
import cv2
import numpy as np


s3 = boto3.client("s3")
bucket = os.environ["S3_BUCKET_NAME"]
max_dimension = int(os.getenv("MAX_DEBLUR_DIMENSION", "2048"))
cv2.setNumThreads(1)
net = None


def get_net():
    global net
    if net is None:
        # Lazy initialization keeps model loading out of Lambda's short init
        # phase. The loaded network is reused by warm environments.
        net = cv2.dnn.readNet("/opt/models/deblurring_nafnet_2025may.onnx")
    return net


def update_job(job_id: str, values: dict) -> None:
    db_url = os.environ["DB_URL"].rstrip("/")
    service_key = os.environ["DB_SERVICE_KEY"]
    request = urllib.request.Request(
        f"{db_url}/rest/v1/jobs?id=eq.{job_id}",
        data=json.dumps(values).encode(),
        method="PATCH",
        headers={
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
    )
    with urllib.request.urlopen(request, timeout=15):
        pass


def process(body: dict) -> None:
    job_id = body["job_id"]
    user_id = body["user_id"]
    input_key = body["file_url"]
    suffix = os.path.splitext(input_key)[1] or ".jpg"
    input_path = f"/tmp/{job_id}{suffix}"
    output_path = f"/tmp/{job_id}.jpg"
    output_key = f"processed/{user_id}/{job_id}.jpg"

    try:
        s3.download_file(bucket, input_key, input_path)
        image = cv2.imread(input_path)
        if image is None:
            raise RuntimeError("Failed to decode uploaded image")

        height, width = image.shape[:2]
        largest = max(height, width)
        if largest > max_dimension:
            scale = max_dimension / largest
            image = cv2.resize(
                image,
                (max(1, round(width * scale)), max(1, round(height * scale))),
                interpolation=cv2.INTER_AREA,
            )

        height, width = image.shape[:2]
        blob = cv2.dnn.blobFromImage(
            image,
            scalefactor=1 / 255.0,
            size=(width, height),
            swapRB=True,
            crop=False,
        )
        model = get_net()
        model.setInput(blob)
        output = model.forward().squeeze(0)
        output = np.transpose(output, (1, 2, 0))
        output = np.clip(output * 255, 0, 255).astype(np.uint8)
        output = cv2.cvtColor(output, cv2.COLOR_RGB2BGR)
        cv2.imwrite(output_path, output)

        s3.upload_file(
            output_path,
            bucket,
            output_key,
            ExtraArgs={"ContentType": "image/jpeg"},
        )
        update_job(job_id, {"status": "done", "progress": 100, "output_key": output_key})
    except Exception:
        try:
            update_job(job_id, {"status": "failed"})
        finally:
            raise
    finally:
        for path in (input_path, output_path):
            if os.path.exists(path):
                os.remove(path)


def handler(event, context):
    failures = []
    for record in event.get("Records", []):
        try:
            process(json.loads(record["body"]))
        except Exception:
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}
