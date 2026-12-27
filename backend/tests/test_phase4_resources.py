"""Phase 4 resource-management tests: cleanup, cancellation, timeouts, concurrency & stages."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pymupdf
import pytest
from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.job_manager import JobManager, JobRecord, JobStatus
from app.main import create_app
from app.services.smart_replace_workspace import apply_unified_workspace_task
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path):
    test_settings = Settings(
        env="test",
        temp_dir=str(tmp_path / "docmorph_runtime"),
        cors_origins="http://localhost:5173",
        max_workers=2,
        output_ttl_seconds=1,
        upload_ttl_seconds=1,
    )
    app = create_app(test_settings)
    with TestClient(app) as c:
        yield c


def _upload(client: TestClient, filename: str, data: bytes) -> dict:
    init = client.post(
        "/api/v1/uploads/init",
        json={"filename": filename, "size_bytes": len(data), "total_chunks": 1},
    )
    assert init.status_code == 200, init.text
    uid = init.json()["upload_id"]
    client.put(f"/api/v1/uploads/{uid}/chunks/0", content=data).raise_for_status()
    return client.post(f"/api/v1/uploads/{uid}/complete").json()


def _wait(client: TestClient, job_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/api/v1/jobs/{job_id}").json()
        if body["status"] in {"completed", "failed", "cancelled", "expired"}:
            return body
        time.sleep(0.1)
    raise AssertionError(f"Job {job_id} timed out")


def test_smart_replace_workspace_cleans_intermediate_stage_dirs(tmp_path: Path) -> None:
    src_pdf = tmp_path / "src.pdf"
    pdf = pymupdf.open()
    for i in range(10):
        pdf.new_page().insert_text((72, 100), f"Owner: Rahul Sharma (page {i + 1})")
    pdf.save(str(src_pdf))
    pdf.close()

    job_dir = tmp_path / "job_work"
    job_dir.mkdir()
    doc = DocumentRecord(
        document_id="doc_stage_test",
        session_owner="ses_test",
        filename="src.pdf",
        extension=".pdf",
        media_type="application/pdf",
        file_path=src_pdf,
        work_dir=tmp_path,
        size_bytes=src_pdf.stat().st_size,
        page_count=10,
    )
    job = JobRecord(job_id="job_stage", session_owner="ses_test", operation="sr", work_dir=job_dir)
    apply_unified_workspace_task(
        job,
        doc,
        Settings(env="test", temp_dir=str(tmp_path / "rt")),
        text_rules=[{"rule_id": "t1", "find_text": "Rahul Sharma", "replace_text": "Aarav Patel"}],
        date_rules=[],
        excluded_match_ids=[],
        page_numbers={
            "enabled": True,
            "mode": "add",
            "fmt": "numeric",
            "start_number": 1,
            "position": "footer",
            "alignment": "center",
        },
    )
    assert job.output_path is not None and job.output_path.exists()
    assert not (job_dir / "stage1_text").exists()
    assert not (job_dir / "stage2_pages").exists()


def test_job_timeout_fails_cleanly_and_removes_workdir(tmp_path: Path) -> None:
    from app.core.file_manager import FileManager

    settings = Settings(env="test", temp_dir=str(tmp_path / "rt"), job_timeout_seconds=1)
    fm = FileManager(settings)
    jm = JobManager(settings, fm)
    try:
        rec = jm.create_job(session_owner="ses_t", operation="slow-test")
        rec.timeout_seconds = 0.1
        work_dir = rec.work_dir
        assert work_dir.exists()

        def _slow(job: JobRecord) -> None:
            for _ in range(20):
                time.sleep(0.05)
                job.check_cancelled()

        jm.submit_job(rec, _slow)
        deadline = time.time() + 5.0
        while time.time() < deadline and rec.status not in {JobStatus.FAILED, JobStatus.COMPLETED}:
            time.sleep(0.05)
        assert rec.status == JobStatus.FAILED
        assert rec.error_code == "PROCESSING_TIMEOUT"
        assert not work_dir.exists()
    finally:
        jm.shutdown()


def test_job_cancellation_cleans_temp_workdir(tmp_path: Path) -> None:
    from app.core.file_manager import FileManager

    settings = Settings(env="test", temp_dir=str(tmp_path / "rt"))
    fm = FileManager(settings)
    jm = JobManager(settings, fm)
    started = threading.Event()
    try:
        rec = jm.create_job(session_owner="ses_c", operation="cancel-test")
        work_dir = rec.work_dir

        def _cancellable(job: JobRecord) -> None:
            started.set()
            for _ in range(100):
                job.check_cancelled()
                time.sleep(0.02)

        jm.submit_job(rec, _cancellable)
        assert started.wait(timeout=3.0)
        jm.cancel_job(rec.job_id, "ses_c")
        deadline = time.time() + 5.0
        while time.time() < deadline and rec.status != JobStatus.CANCELLED:
            time.sleep(0.05)
        assert rec.status == JobStatus.CANCELLED
        assert not work_dir.exists()
    finally:
        jm.shutdown()


def test_concurrent_jobs_complete_independently(client: TestClient) -> None:
    docs = []
    for i in range(4):
        pdf = pymupdf.open()
        pdf.new_page().insert_text((72, 100), f"Concurrent doc {i}: Rahul Sharma")
        docs.append(_upload(client, f"conc_{i}.pdf", pdf.tobytes()))
        pdf.close()

    job_ids = []
    for d in docs:
        j = client.post(
            "/api/v1/smart-replace/workspace/apply",
            json={
                "document_id": d["document_id"],
                "text_rules": [
                    {"rule_id": "t1", "find_text": "Rahul Sharma", "replace_text": "Aarav Patel"}
                ],
            },
        ).json()
        job_ids.append(j["job_id"])

    for jid in job_ids:
        st = _wait(client, jid)
        assert st["status"] == "completed", st
        assert st["progress_percent"] == 100.0
