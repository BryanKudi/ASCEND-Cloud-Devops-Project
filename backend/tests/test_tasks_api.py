"""API-level tests for the /tasks + /upload endpoints via FastAPI's TestClient.

Supabase, SQS and S3 are all replaced with in-memory fakes, and the auth
dependency is overridden so we don't need a real JWT.
"""
import pytest
from fastapi.testclient import TestClient

import main
from routers import tasks as tasks_module
from routers.auth import get_current_user, User


# --- fakes for the external boundaries -------------------------------------
class FakeResult:
    def __init__(self, data):
        self.data = data


class FakeTable:

    def __init__(self, insert_id="job-123"):
        self.insert_id = insert_id
        self.inserted = None
        self.rows = []
        self.selecting = False
        self.deleting = False
        self._excluded = []
        self.updates = []

    def update(self, values):
        self.updates.append(values)
        return self

    def insert(self, row):
        self.inserted = row
        return self

    def select(self, *columns):
        self.selecting = True
        return self

    def delete(self):
        self.deleting = True
        return self

    def eq(self, column, value):
        return self

    def neq(self, column, value):
        self._excluded.append((column, value))
        return self

    def execute(self):
        if self.selecting or self.deleting:
            rows = [r for r in self.rows if all(r.get(c) != v for c, v in self._excluded)]
            self._excluded = []
            if self.deleting:
                self.rows = [r for r in self.rows if r not in rows]
            self.selecting = self.deleting = False
            return FakeResult(rows)
        return FakeResult([{"id": self.insert_id}])


class FakeDB:
    def __init__(self):
        self.jobs = FakeTable()

    def table(self, name):
        assert name == "jobs"
        return self.jobs


class FakeQueue:
    def __init__(self):
        self.messages = []

    def send(self, body):
        self.messages.append(body)


# --- fixtures ---------------------------------------------------------------
@pytest.fixture
def fake_queue(monkeypatch):
    q = FakeQueue()
    monkeypatch.setattr(tasks_module, "queue", q)
    return q


@pytest.fixture
def fake_db(monkeypatch):
    db = FakeDB()
    monkeypatch.setattr(tasks_module, "database", db)
    return db


@pytest.fixture
def client(fake_queue, fake_db):
    main.app.dependency_overrides[get_current_user] = lambda: User(id="u1", username="alice")
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


# --- tests ------------------------------------------------------------------
def test_create_video_quality_task_enqueues_with_user_id(client, fake_queue, fake_db):
    resp = client.post(
        "/tasks",
        json={"type": "video_quality", "file_url": "uploads/u1/a.mp4", "resolution": "1080p"},
    )
    assert resp.status_code == 200
    assert resp.json()["task_id"] == "job-123"

    # DB row: request fields mapped onto the jobs columns
    assert fake_db.jobs.inserted["job_type"] == "video_quality"
    assert fake_db.jobs.inserted["input_key"] == "uploads/u1/a.mp4"
    assert fake_db.jobs.inserted["user_id"] == "u1"

    # SQS payload: job_id + user_id + the full typed job
    msg = fake_queue.messages[0]
    assert msg["job_id"] == "job-123"
    assert msg["user_id"] == "u1"
    assert msg["type"] == "video_quality"
    assert msg["resolution"] == "1080p"


def test_create_extract_audio_task_enqueues(client, fake_queue, fake_db):
    resp = client.post(
        "/tasks",
        json={"type": "extract_audio", "file_url": "uploads/u1/a.mp4", "format": "mp3"},
    )
    assert resp.status_code == 200
    assert fake_db.jobs.inserted["job_type"] == "extract_audio"

    msg = fake_queue.messages[0]
    assert msg["type"] == "extract_audio"
    assert msg["format"] == "mp3"


def test_create_task_rejects_unknown_type(client):
    resp = client.post("/tasks", json={"type": "nope", "file_url": "k"})
    assert resp.status_code == 422


def test_create_task_rejects_bad_resolution(client):
    resp = client.post(
        "/tasks",
        json={"type": "video_quality", "file_url": "k", "resolution": "480p"},
    )
    assert resp.status_code == 422


def test_create_task_rejects_other_users_file(client, fake_queue, fake_db):
    resp = client.post(
        "/tasks",
        json={"type": "video_quality", "file_url": "uploads/u2/a.mp4", "resolution": "720p"},
    )
    assert resp.status_code == 403
    assert fake_db.jobs.inserted is None
    assert fake_queue.messages == []


def test_create_task_rejects_prefix_lookalike(client):
    # "uploads/u1x/..." starts with "uploads/u1" but belongs to user u1x.
    resp = client.post(
        "/tasks",
        json={"type": "video_quality", "file_url": "uploads/u1x/a.mp4", "resolution": "720p"},
    )
    assert resp.status_code == 403


def test_create_task_rejects_unimplemented_type(client, fake_queue):
    resp = client.post(
        "/tasks",
        json={"type": "transcode", "file_url": "uploads/u1/a.mp4", "format": "mp4", "resolution": "720p"},
    )
    assert resp.status_code == 400
    assert fake_queue.messages == []


def test_result_404_when_job_has_no_output(client, fake_db):
    fake_db.jobs.rows = [{"output_key": None}]
    resp = client.get("/tasks/job-123/result")
    assert resp.status_code == 404


def test_result_returns_presigned_url(client, fake_db, monkeypatch):
    fake_db.jobs.rows = [{"output_key": "processed/u1/out.mp4"}]
    monkeypatch.setattr(tasks_module.s3, "get_output_url", lambda key: f"https://signed/{key}")
    resp = client.get("/tasks/job-123/result")
    assert resp.json() == {"output_file_url": "https://signed/processed/u1/out.mp4"}


# --- internal ZIP ("bundle") jobs are invisible through /tasks --------------
BUNDLE_ROW = {
    "id": "b1",
    "job_type": "bundle",
    "status": "done",
    "progress": 100,
    "input_key": "bundles/u1/m.json",
    "output_key": "bundles/u1/r.zip",
}
NORMAL_ROW = {
    "id": "j1",
    "job_type": "image_resize",
    "status": "done",
    "progress": 100,
    "input_key": "uploads/u1/a.png",
    "output_key": "processed/u1/a.png",
}


def test_create_task_rejects_bundle_type(client, fake_queue, fake_db):
    # Not in the public JobRequest union, so it fails validation like any unknown type.
    resp = client.post("/tasks", json={"type": "bundle", "file_url": "uploads/u1/m.json"})
    assert resp.status_code == 422
    assert fake_db.jobs.inserted is None
    assert fake_queue.messages == []


def test_list_tasks_hides_bundles(client, fake_db):
    fake_db.jobs.rows = [dict(NORMAL_ROW), dict(BUNDLE_ROW)]
    tasks = client.get("/tasks").json()["tasks"]
    assert [t["id"] for t in tasks] == ["j1"]


@pytest.mark.parametrize("path", ["/tasks/b1", "/tasks/b1/files", "/tasks/b1/result"])
def test_task_endpoints_404_for_bundles(client, fake_db, path):
    fake_db.jobs.rows = [dict(BUNDLE_ROW)]
    assert client.get(path).status_code == 404


def test_delete_task_404_for_bundle_and_keeps_its_files(client, fake_db, monkeypatch):
    deleted = []
    monkeypatch.setattr(tasks_module.s3, "delete_object", deleted.append)
    fake_db.jobs.rows = [dict(BUNDLE_ROW)]

    assert client.delete("/tasks/b1").status_code == 404
    assert deleted == []
    assert fake_db.jobs.rows == [BUNDLE_ROW]


def test_tasks_requires_auth():
    # No dependency override here → HTTPBearer rejects the missing header
    # (401/403 depending on the FastAPI version).
    main.app.dependency_overrides.clear()
    c = TestClient(main.app)
    resp = c.post(
        "/tasks",
        json={"type": "video_quality", "file_url": "k", "resolution": "720p"},
    )
    assert resp.status_code in (401, 403)


def test_upload_returns_key(monkeypatch):
    pytest.importorskip("multipart")  # needs python-multipart
    monkeypatch.setattr(
        tasks_module.s3,
        "upload_stream",
        lambda user_id, filename, fileobj, content_type, prefix="uploads": f"uploads/{user_id}/{filename}",
    )
    main.app.dependency_overrides[get_current_user] = lambda: User(id="u1", username="alice")
    try:
        c = TestClient(main.app)
        resp = c.post("/upload", files={"file": ("a.mp4", b"data", "video/mp4")})
        assert resp.status_code == 200
        assert resp.json()["file_key"] == "uploads/u1/a.mp4"
    finally:
        main.app.dependency_overrides.clear()


def test_health_endpoint():
    c = TestClient(main.app)
    assert c.get("/").json() == {"status": "backend running"}


def batch_payload():
    return {"name": "Photo pack", "jobs": [
        {"type": "image_resize", "file_url": "uploads/u1/a.png", "width": 500, "height": 500},
        {"type": "image_resize", "file_url": "uploads/u1/b.png", "width": 500, "height": 500},
        {"type": "format_converter", "file_url": "uploads/u1/a.png", "input_format": "png", "output_format": "webp"},
    ]}


def test_batch_saves_membership_and_preserves_worker_payload(client, fake_db, fake_queue):
    response = client.post("/task-batches", json=batch_payload())
    assert response.status_code == 200
    result = response.json()
    rows = fake_db.jobs.inserted
    assert len(rows) == len(fake_queue.messages) == 3
    assert {row["batch_id"] for row in rows} == {result["batch_id"]}
    assert {row["batch_name"] for row in rows} == {"Photo pack"}
    assert {row["user_id"] for row in rows} == {"u1"}
    assert [row["id"] for row in rows] == result["task_ids"]
    assert len(set(result["task_ids"])) == 3
    assert fake_queue.messages[0]["width"] == 500
    assert fake_queue.messages[2]["output_format"] == "webp"
    assert all("batch_id" not in message for message in fake_queue.messages)


def test_batch_checks_every_owner_before_any_write(client, fake_db, fake_queue):
    payload = batch_payload()
    payload["jobs"][-1]["file_url"] = "uploads/u2/private.png"
    assert client.post("/task-batches", json=payload).status_code == 403
    assert fake_db.jobs.inserted is None
    assert fake_queue.messages == []


@pytest.mark.parametrize("jobs", [[], [batch_payload()["jobs"][0]] * 161])
def test_batch_size_bounds(client, fake_db, jobs):
    assert client.post("/task-batches", json={"name": "Photos", "jobs": jobs}).status_code == 422
    assert fake_db.jobs.inserted is None


def test_batch_rejects_unsupported_operation_before_enqueue(client, fake_db, fake_queue):
    payload = batch_payload()
    payload["jobs"].append({"type": "transcribe", "file_url": "uploads/u1/a.mp4", "language": "en"})
    assert client.post("/task-batches", json=payload).status_code == 400
    assert fake_db.jobs.inserted is None
    assert fake_queue.messages == []


def test_batch_queue_failure_keeps_all_members_and_marks_failed(client, fake_db, fake_queue, monkeypatch):
    send = fake_queue.send
    calls = 0

    def flaky_send(body):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("Queue unavailable")
        send(body)

    monkeypatch.setattr(fake_queue, "send", flaky_send)
    response = client.post("/task-batches", json=batch_payload())
    assert response.status_code == 200
    assert response.json()["failed_count"] == 1
    assert len(fake_db.jobs.inserted) == 3
    assert len(fake_queue.messages) == 2
    assert fake_db.jobs.updates == [{"status": "failed"}]


def test_batch_requires_auth():
    main.app.dependency_overrides.clear()
    assert TestClient(main.app).post("/task-batches", json=batch_payload()).status_code in (401, 403)
