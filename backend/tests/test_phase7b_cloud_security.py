"""Phase 7B tests: cloud config profiles, rate limits, quotas, subprocess timeout, and SPA."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from app.api.routes.documents import _get_doc_lock, prune_preview_locks
from app.config import Settings
from app.core.exceptions import InsufficientResourcesError, RateLimitError, ServiceBusyError
from app.core.file_manager import FileManager
from app.core.job_manager import JobManager
from app.core.rate_limiter import SlidingWindowRateLimiter, get_client_ip
from app.core.security import run_safe_subprocess
from app.main import create_app
from fastapi import Request
from fastapi.testclient import TestClient


def _cloud_settings(tmp_path: Path, **overrides) -> Settings:
    params = {
        "env": "production",
        "deployment_mode": "cloud",
        "temp_dir": str(tmp_path / "cloud_runtime"),
        "allowed_hosts": "testserver,docmorph.onrender.com",
        "cors_origins": "https://docmorph.onrender.com",
        "cookie_secure": False,  # TestClient uses plain HTTP
    }
    params.update(overrides)
    return Settings(**params)


def test_local_and_cloud_configuration_profiles(tmp_path: Path) -> None:
    local = Settings(env="test", temp_dir=str(tmp_path / "local"))
    assert local.deployment_mode == "local"
    assert local.max_file_size_bytes == 500 * 1024 * 1024
    assert local.max_combined_upload_bytes == 1024 * 1024 * 1024
    assert local.max_merge_files == 50
    assert local.max_pdf_pages == 2000
    assert local.max_ocr_pages == 500
    assert local.rate_limit_enabled is False
    assert local.cookie_secure is False
    assert local.enable_api_docs is True

    cloud = Settings(env="production", deployment_mode="cloud", temp_dir=str(tmp_path / "cloud"))
    assert cloud.is_cloud is True
    assert cloud.max_file_size_bytes == 20 * 1024 * 1024
    assert cloud.max_combined_upload_bytes == 50 * 1024 * 1024
    assert cloud.max_merge_files == 10
    assert cloud.max_pdf_pages == 100
    assert cloud.max_ocr_pages == 10
    assert cloud.max_workers == 1
    assert cloud.max_concurrent_heavy_jobs == 1
    assert cloud.max_queued_jobs == 3
    assert cloud.max_docs_per_session == 15
    assert cloud.max_runtime_storage_bytes == 250 * 1024 * 1024
    assert cloud.output_ttl_seconds == 900
    assert cloud.upload_ttl_seconds == 900
    assert cloud.job_timeout_seconds == 120
    assert cloud.cookie_secure is True
    assert cloud.trust_proxy_headers is True
    assert cloud.rate_limit_enabled is True
    assert cloud.enable_api_docs is False

    # Explicit override wins over cloud default
    custom = Settings(deployment_mode="cloud", max_pdf_pages=50, temp_dir=str(tmp_path / "c2"))
    assert custom.max_pdf_pages == 50
    assert custom.max_ocr_pages == 10


def test_cloud_capabilities_headers_and_disabled_docs(tmp_path: Path) -> None:
    app = create_app(_cloud_settings(tmp_path))
    with TestClient(app) as client:
        caps = client.get("/api/v1/capabilities")
        assert caps.status_code == 200
        body = caps.json()
        assert body["deployment_mode"] == "cloud"
        assert body["source_url"].startswith("https://github.com/")
        assert body["limits"]["max_file_size_bytes"] == 20 * 1024 * 1024
        assert body["limits"]["max_ocr_pages"] == 10
        assert body["limits"]["rate_limit_enabled"] is True

        # HSTS + PDF.js-compatible CSP emitted in cloud mode
        assert "strict-transport-security" in caps.headers
        csp = caps.headers.get("content-security-policy", "")
        assert "default-src 'self'" in csp
        assert "worker-src 'self' blob:" in csp

        # Public OpenAPI docs disabled by default in cloud profile
        assert client.get("/docs").status_code == 404


def test_chunk_upload_bounded_streaming_and_session_limit(tmp_path: Path) -> None:
    settings = _cloud_settings(
        tmp_path,
        chunk_size_bytes=1024,
        max_file_size_bytes=4096,
        max_docs_per_session=1,
        rate_limit_enabled=False,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        init = client.post(
            "/api/v1/uploads/init",
            json={"filename": "ok.txt", "size_bytes": 100, "total_chunks": 1},
        )
        assert init.status_code == 200
        uid = init.json()["upload_id"]

        # Oversized chunk rejected with 413 before writing to disk
        oversized = b"A" * (1024 + 64 * 1024 + 10)
        res = client.put(f"/api/v1/uploads/{uid}/chunks/0", content=oversized)
        assert res.status_code == 413
        assert res.json()["code"] == "FILE_TOO_LARGE"

        # Valid upload succeeds
        assert (
            client.put(f"/api/v1/uploads/{uid}/chunks/0", content=b"x" * 100).status_code == 200
        )
        assert client.post(f"/api/v1/uploads/{uid}/complete").status_code == 200

        # Second upload in same session blocked by max_docs_per_session=1
        second = client.post(
            "/api/v1/uploads/init",
            json={"filename": "second.txt", "size_bytes": 10, "total_chunks": 1},
        )
        assert second.status_code == 400
        assert second.json()["code"] == "SESSION_LIMIT_REACHED"


def test_rate_limiting_and_health_exemption(tmp_path: Path) -> None:
    limiter = SlidingWindowRateLimiter(window_seconds=60.0)
    limiter.check("uploads", "203.0.113.10", 2)
    limiter.check("uploads", "203.0.113.10", 2)
    with pytest.raises(RateLimitError):
        limiter.check("uploads", "203.0.113.10", 2)

    settings = _cloud_settings(
        tmp_path,
        rate_limit_uploads_per_minute=2,
        rate_limit_api_per_minute=100,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        hdrs = {"True-Client-IP": "198.51.100.7", "X-Forwarded-For": "198.51.100.7, 10.0.0.1"}
        for _ in range(2):
            r = client.post(
                "/api/v1/uploads/init",
                json={"filename": "r.txt", "size_bytes": 10, "total_chunks": 1},
                headers=hdrs,
            )
            assert r.status_code == 200
        blocked = client.post(
            "/api/v1/uploads/init",
            json={"filename": "r.txt", "size_bytes": 10, "total_chunks": 1},
            headers=hdrs,
        )
        assert blocked.status_code == 429
        ra_val = blocked.headers.get("retry-after", "")
        assert ra_val.isdigit() and 1 <= int(ra_val) <= 60

        # Different trusted edge client IP is unaffected
        other = client.post(
            "/api/v1/uploads/init",
            json={"filename": "r.txt", "size_bytes": 10, "total_chunks": 1},
            headers={"True-Client-IP": "198.51.100.8"},
        )
        assert other.status_code == 200

        # Missing True-Client-IP/CF-Connecting-IP: rotating spoofed XFF must NOT bypass 429!
        for fake_idx in range(2):
            client.post(
                "/api/v1/uploads/init",
                json={"filename": "x.txt", "size_bytes": 10, "total_chunks": 1},
                headers={"X-Forwarded-For": f"203.0.113.{fake_idx + 1}"},
            )
        spoof_blocked = client.post(
            "/api/v1/uploads/init",
            json={"filename": "x.txt", "size_bytes": 10, "total_chunks": 1},
            headers={"X-Forwarded-For": "203.0.113.99"},
        )
        assert spoof_blocked.status_code == 429

        # Health endpoint is never rate limited
        assert client.get("/api/v1/health", headers=hdrs).status_code == 200


def test_runtime_storage_quota_and_job_queue_bound(tmp_path: Path) -> None:
    settings = _cloud_settings(
        tmp_path,
        max_runtime_storage_bytes=1024,
        min_free_disk_bytes=1,
        max_queued_jobs=1,
    )
    fm = FileManager(settings)
    fm.ensure_directories()
    (fm.uploads_dir / "blob.bin").write_bytes(b"0" * 900)
    with pytest.raises(InsufficientResourcesError):
        fm.check_disk_space(200)

    jm = JobManager(settings, fm)
    try:
        jm.create_job(session_owner="s1", operation="test-op")
        with pytest.raises(ServiceBusyError):
            jm.create_job(session_owner="s2", operation="test-op")
    finally:
        jm.shutdown()


def test_subprocess_timeout_and_preview_lock_pruning() -> None:
    with pytest.raises(subprocess.TimeoutExpired):
        run_safe_subprocess([sys.executable, "-c", "import time; time.sleep(5)"], timeout=1)

    _get_doc_lock("doc_expired_test_1")
    _get_doc_lock("doc_active_test_2")
    removed = prune_preview_locks({"doc_active_test_2"})
    assert removed >= 1


def test_same_origin_spa_serving_and_api_404(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>DocMorph SPA</body></html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg></svg>", encoding="utf-8")

    settings = _cloud_settings(tmp_path, frontend_dist_dir=str(dist))
    app = create_app(settings)
    with TestClient(app) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert "DocMorph SPA" in home.text

        tool_route = client.get("/tools/smart-replace")
        assert tool_route.status_code == 200
        assert "DocMorph SPA" in tool_route.text

        asset = client.get("/assets/app.js")
        assert asset.status_code == 200
        assert "console.log('ok');" in asset.text

        favicon = client.get("/favicon.svg")
        assert favicon.status_code == 200

        missing_api = client.get("/api/v1/does-not-exist")
        assert missing_api.status_code == 404
        assert missing_api.json()["code"] == "NOT_FOUND"

        # Disabled OpenAPI docs must return explicit 404 JSON, never SPA index.html
        for docs_path in ("/docs", "/docs/", "/docs/oauth2-redirect", "/redoc", "/openapi.json"):
            res = client.get(docs_path)
            assert res.status_code == 404, f"{docs_path} returned {res.status_code}"
            assert "DocMorph SPA" not in res.text
            assert res.json()["code"] == "NOT_FOUND"

    # Local mode with SPA dist mounted must still serve actual Swagger/OpenAPI docs
    local_settings = Settings(
        env="test",
        deployment_mode="local",
        frontend_dist_dir=str(dist),
        temp_dir=str(tmp_path / "local_spa"),
    )
    local_app = create_app(local_settings)
    with TestClient(local_app) as client:
        docs_res = client.get("/docs")
        assert docs_res.status_code == 200
        assert "swagger-ui" in docs_res.text.lower()
        assert client.get("/redoc").status_code == 200
        assert client.get("/openapi.json").status_code == 200


def test_failed_and_timed_out_jobs_remove_temp_files(tmp_path: Path) -> None:
    import time

    from app.core.exceptions import ValidationError
    from app.core.job_manager import JobStatus

    settings = _cloud_settings(tmp_path, job_timeout_seconds=1)
    fm = FileManager(settings)
    fm.ensure_directories()
    jm = JobManager(settings, fm)
    try:
        def _fail_task(rec) -> None:
            (rec.work_dir / "temp_fail.bin").write_bytes(b"secret_temp")
            raise ValidationError("synthetic fail")

        def _timeout_task(rec) -> None:
            (rec.work_dir / "temp_timeout.bin").write_bytes(b"secret_temp")
            rec.timeout_seconds = 0.05
            time.sleep(0.12)
            rec.check_cancelled()

        j_fail = jm.create_job(session_owner="s1", operation="compress-pdf")
        j_to = jm.create_job(session_owner="s1", operation="compress-pdf")
        jm.submit_job(j_fail, _fail_task)
        jm.submit_job(j_to, _timeout_task)

        deadline = time.time() + 10.0
        while time.time() < deadline and (
            j_fail.status != JobStatus.FAILED or j_to.status != JobStatus.FAILED
        ):
            time.sleep(0.05)

        assert j_fail.status == JobStatus.FAILED
        assert j_to.status == JobStatus.FAILED
        assert j_to.error_code == "PROCESSING_TIMEOUT"
        assert not j_fail.work_dir.exists()
        assert not j_to.work_dir.exists()
        assert fm.get_runtime_used_bytes() == 0
    finally:
        jm.shutdown()


def test_accurate_retry_after_and_job_status_bucket_recovery(tmp_path: Path) -> None:
    import time

    # Sliding-window Retry-After shrinks accurately as the window ages
    limiter = SlidingWindowRateLimiter(window_seconds=0.6)
    limiter.check("job_status", "203.0.113.5", 1)
    with pytest.raises(RateLimitError) as exc_info:
        limiter.check("job_status", "203.0.113.5", 1)
    assert exc_info.value.retry_after_seconds == 1
    time.sleep(0.65)
    # Recovers cleanly after waiting Retry-After
    limiter.check("job_status", "203.0.113.5", 1)

    # Dedicated bounded job_status bucket isolates status polling from general API bucket
    # while still blocking abusive polling beyond its configured ceiling.
    settings = _cloud_settings(
        tmp_path,
        rate_limit_api_per_minute=1,
        rate_limit_job_status_per_minute=2,
        rate_limit_uploads_per_minute=10,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        hdrs = {"True-Client-IP": "198.51.100.77"}
        # Exhaust the general API bucket (limit=1)
        assert client.get("/api/v1/capabilities", headers=hdrs).status_code == 200
        assert client.get("/api/v1/capabilities", headers=hdrs).status_code == 429

        # Job status polling still has its own bounded budget (limit=2 -> 404, 404, then 429)
        s1 = client.get("/api/v1/jobs/job_missing_1", headers=hdrs)
        s2 = client.get("/api/v1/jobs/job_missing_1", headers=hdrs)
        s3 = client.get("/api/v1/jobs/job_missing_1", headers=hdrs)
        assert s1.status_code == 404
        assert s2.status_code == 404
        assert s3.status_code == 429
        ra = s3.headers.get("retry-after", "")
        assert ra.isdigit() and 1 <= int(ra) <= 60


def test_tiff_cve_2026_137940_defense_in_depth(tmp_path: Path) -> None:
    from app.core.exceptions import ValidationError
    from app.core.security import validate_file_signature
    from PIL import Image

    # Standard 8-bit RGB TIFF passes normally
    rgb_path = tmp_path / "normal.tiff"
    Image.new("RGB", (16, 16), color=(10, 20, 30)).save(rgb_path, format="TIFF")
    validate_file_signature(rgb_path, ".tiff")

    # Signed 32-bit mode-I TIFF (CVE-2026-137940 vector) is blocked
    mode_i_path = tmp_path / "signed32.tiff"
    im = Image.new("I", (4, 4))
    im.putpixel((0, 0), -2147483648)
    im.save(mode_i_path, format="TIFF")
    with pytest.raises(ValidationError) as exc_info:
        validate_file_signature(mode_i_path, ".tiff")
    assert exc_info.value.code == "UNSAFE_TIFF_FORMAT"

    # Multi-page TIFF with signed 32-bit mode-I on a trailing frame is blocked
    mixed_path = tmp_path / "mixed_frames.tiff"
    f1 = Image.new("RGB", (4, 4), color=(255, 255, 255))
    f2 = Image.new("I", (4, 4))
    f2.putpixel((0, 0), -2147483648)
    f1.save(mixed_path, format="TIFF", save_all=True, append_images=[f2])
    with pytest.raises(ValidationError) as exc_info2:
        validate_file_signature(mixed_path, ".tiff")
    assert exc_info2.value.code == "UNSAFE_TIFF_FORMAT"

    # Multi-page TIFF exceeding max_frames (64) is rejected instead of silently passing unchecked
    many_path = tmp_path / "many_frames.tiff"
    base = Image.new("L", (2, 2), color=128)
    base.save(
        many_path,
        format="TIFF",
        save_all=True,
        append_images=[Image.new("L", (2, 2), color=i % 255) for i in range(64)],
    )
    with pytest.raises(ValidationError) as exc_info3:
        validate_file_signature(many_path, ".tiff")
    assert exc_info3.value.code == "TOO_MANY_TIFF_FRAMES"


def test_restricted_access_gate_and_health_exemption(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>DocMorph Preview</body></html>", encoding="utf-8")

    settings = _cloud_settings(
        tmp_path,
        frontend_dist_dir=str(dist),
        access_gate_token="preview_secret_123",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        # Health check always stays reachable for Render probes
        assert client.get("/api/v1/health").status_code == 200

        # Unauthenticated requests receive minimal 401 with no-store & no-referrer
        r_unauth = client.get("/")
        assert r_unauth.status_code == 401
        assert r_unauth.json()["code"] == "ACCESS_RESTRICTED"
        assert r_unauth.headers.get("cache-control") == "no-store"
        assert r_unauth.headers.get("referrer-policy") == "no-referrer"
        assert client.get("/api/v1/capabilities").status_code == 401

        # Query-string tokens are intentionally rejected (prevents URL/log/referrer leakage)
        assert client.get("/?access=preview_secret_123").status_code == 401

        # Header token grants access (preferred for testing)
        r_hdr = client.get(
            "/api/v1/capabilities", headers={"X-DocMorph-Access": "preview_secret_123"}
        )
        assert r_hdr.status_code == 200

        # JSON body login exchanges token for HttpOnly cookie (never in URL)
        assert (
            client.post("/api/v1/access/login", json={"token": "wrong"}).status_code == 401
        )
        r_login = client.post("/api/v1/access/login", json={"token": "preview_secret_123"})
        assert r_login.status_code == 200
        assert "httponly" in r_login.headers.get("set-cookie", "").lower()
        assert r_login.headers.get("cache-control") == "no-store"

        # Subsequent request succeeds via cookie
        r_cookie = client.get("/")
        assert r_cookie.status_code == 200
        assert "DocMorph Preview" in r_cookie.text


def test_opt_in_proxy_diagnostics_never_leaks_raw_values(tmp_path: Path) -> None:
    # Disabled by default -> 404
    off_app = create_app(_cloud_settings(tmp_path / "off"))
    with TestClient(off_app) as client:
        assert client.get("/api/v1/diagnostics/proxy").status_code == 404

    # Enabled with diag token -> 404 on missing/wrong token, safe metadata only on valid token
    on_app = create_app(
        _cloud_settings(
            tmp_path / "on",
            enable_proxy_diagnostics=True,
            diag_token="diag_secret_xyz",
        )
    )
    with TestClient(on_app) as client:
        assert client.get("/api/v1/diagnostics/proxy").status_code == 404
        assert (
            client.get(
                "/api/v1/diagnostics/proxy", headers={"X-DocMorph-Diag-Token": "wrong"}
            ).status_code
            == 404
        )
        res = client.get(
            "/api/v1/diagnostics/proxy",
            headers={
                "X-DocMorph-Diag-Token": "diag_secret_xyz",
                "True-Client-IP": "198.51.100.42",
                "CF-Connecting-IP": "198.51.100.42",
                "X-Forwarded-For": "198.51.100.42, 172.71.10.2, 10.0.0.5",
                "X-Forwarded-Proto": "https",
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["selected_source"] == "true-client-ip"
        assert body["has_true_client_ip"] is True
        assert body["has_cf_connecting_ip"] is True
        assert body["xff_hop_count"] == 3
        assert body["forwarded_proto"] == "https"
        assert body["ip_version"] == 4
        # Raw IP addresses and secrets must never appear in the diagnostic response
        raw_text = res.text
        assert "198.51.100.42" not in raw_text
        assert "172.71.10.2" not in raw_text
        assert "diag_secret_xyz" not in raw_text


def test_render_internal_health_check_and_strict_host_validation(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>DocMorph Cloud</body></html>", encoding="utf-8")

    settings = _cloud_settings(
        tmp_path,
        frontend_dist_dir=str(dist),
        allowed_hosts="docmorph-992a.onrender.com,127.0.0.1,localhost",
        cors_origins="https://docmorph-992a.onrender.com",
        access_gate_token="gate_token_abc",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        # Internal Render probes & valid public host succeed on exact GET/HEAD /api/v1/health
        for probe_host in (
            "10.237.24.252:10000",
            "10.0.0.1:10000",
            "docmorph-992a:10000",
            "docmorph-992a.onrender.com",
            "127.0.0.1:10000",
            "localhost:10000",
        ):
            r = client.get("/api/v1/health", headers={"Host": probe_host})
            assert r.status_code == 200, f"Host={probe_host} returned {r.status_code}: {r.text}"
            assert r.json()["status"] == "ok"

        assert (
            client.head("/api/v1/health", headers={"Host": "10.237.24.252:10000"}).status_code
            == 200
        )

        # Untrusted/internal hosts stay strictly BLOCKED (400) on every other route & method
        for bad_host in ("evil.example.com", "10.237.24.252:10000"):
            assert client.get("/", headers={"Host": bad_host}).status_code == 400
            assert (
                client.get("/api/v1/capabilities", headers={"Host": bad_host}).status_code == 400
            )
            assert client.get("/api/v1/health/", headers={"Host": bad_host}).status_code == 400
            assert (
                client.get("/api/v1/health/extra", headers={"Host": bad_host}).status_code == 400
            )
            assert client.post("/api/v1/health", headers={"Host": bad_host}).status_code == 400

        # Valid public host still enforces the restricted access gate on non-health routes
        r_gated = client.get("/", headers={"Host": "docmorph-992a.onrender.com"})
        assert r_gated.status_code == 401
        assert r_gated.json()["code"] == "ACCESS_RESTRICTED"
        r_cap = client.get(
            "/api/v1/capabilities", headers={"Host": "docmorph-992a.onrender.com"}
        )
        assert r_cap.status_code == 401


def test_cloud_health_response_minimized_and_local_preserved(tmp_path: Path) -> None:
    cloud_app = create_app(_cloud_settings(tmp_path / "cloud"))
    with TestClient(cloud_app) as client:
        res = client.get("/api/v1/health")
        assert res.status_code == 200
        body = res.json()
        assert body == {"status": "ok", "app": "DocMorph", "version": "1.0.0"}
        assert "free_disk_bytes" not in body
        assert "uptime_seconds" not in body
        assert "environment" not in body
        assert "job_persistence" not in body
        assert client.head("/api/v1/health").status_code == 200

    local_app = create_app(
        Settings(env="test", deployment_mode="local", temp_dir=str(tmp_path / "local"))
    )
    with TestClient(local_app) as client:
        res = client.get("/api/v1/health")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["environment"] == "test"
        assert isinstance(body["uptime_seconds"], (int, float))
        assert isinstance(body["free_disk_bytes"], int)
        assert "in-memory" in body["job_persistence"]


def _fake_request(headers: dict[str, str], client_host: str = "10.0.0.99") -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/test",
        "headers": [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in headers.items()],
        "client": (client_host, 12345),
    }
    return Request(scope)


def test_proxy_spoofing_protection_and_shared_heavy_semaphore(tmp_path: Path) -> None:
    # Local mode (trust_proxy_headers=False) strictly ignores all proxy headers
    req_spoof = _fake_request(
        {
            "X-Forwarded-For": "1.2.3.4",
            "True-Client-IP": "5.6.7.8",
            "CF-Connecting-IP": "9.10.11.12",
        },
        client_host="127.0.0.1",
    )
    assert get_client_ip(req_spoof, trust_proxy_headers=False) == "127.0.0.1"

    # Render/CF mode prefers spoof-resistant True-Client-IP / CF-Connecting-IP over XFF
    assert get_client_ip(req_spoof, trust_proxy_headers=True, trusted_proxy_hops=0) == "5.6.7.8"
    req_cf = _fake_request(
        {"X-Forwarded-For": "1.2.3.4, 203.0.113.55", "CF-Connecting-IP": "198.51.100.42"}
    )
    assert get_client_ip(req_cf, trust_proxy_headers=True, trusted_proxy_hops=0) == "198.51.100.42"

    # Right-to-left hop ignores attacker-injected leftmost X-Forwarded-For entry
    req_xff = _fake_request({"X-Forwarded-For": "1.2.3.4, 203.0.113.55"})
    assert get_client_ip(req_xff, trust_proxy_headers=True, trusted_proxy_hops=1) == "203.0.113.55"

    # Invalid spoofed IP falls back safely to socket peer
    req_bad = _fake_request({"X-Forwarded-For": "not-an-ip"}, client_host="10.0.0.5")
    assert get_client_ip(req_bad, trust_proxy_headers=True) == "10.0.0.5"

    # Missing True-Client-IP/CF-Connecting-IP with trusted_proxy_hops=0 NEVER trusts leftmost XFF
    req_xff_only = _fake_request(
        {"X-Forwarded-For": "203.0.113.99, 172.71.10.2, 10.0.0.8"},
        client_host="10.0.0.5",
    )
    assert get_client_ip(req_xff_only, trust_proxy_headers=True, trusted_proxy_hops=0) == "10.0.0.5"

    # Too few XFF hops relative to trusted_proxy_hops falls back to socket peer
    req_short = _fake_request(
        {"X-Forwarded-For": "203.0.113.99, 172.71.10.2"},
        client_host="10.0.0.5",
    )
    assert get_client_ip(req_short, trust_proxy_headers=True, trusted_proxy_hops=3) == "10.0.0.5"

    # Malformed True-Client-IP skips to valid CF-Connecting-IP, then socket peer if both malformed
    req_malformed = _fake_request(
        {"True-Client-IP": "garbage", "CF-Connecting-IP": "198.51.100.44"},
        client_host="10.0.0.5",
    )
    assert get_client_ip(req_malformed, trust_proxy_headers=True) == "198.51.100.44"
    req_all_bad = _fake_request(
        {"True-Client-IP": "bad", "CF-Connecting-IP": "999.999.999.999", "X-Real-IP": "nope"},
        client_host="10.0.0.5",
    )
    assert get_client_ip(req_all_bad, trust_proxy_headers=True) == "10.0.0.5"

    # Shared heavy_job_semaphore serializes ALL document-processing job operations
    settings = _cloud_settings(tmp_path, max_workers=2, max_concurrent_heavy_jobs=1)
    fm = FileManager(settings)
    fm.ensure_directories()
    jm = JobManager(settings, fm)
    try:
        import threading
        import time

        active = 0
        peak = 0
        lock = threading.Lock()

        def _work(_rec) -> None:
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.15)
            with lock:
                active -= 1

        j1 = jm.create_job(session_owner="s1", operation="compress-pdf")
        j2 = jm.create_job(session_owner="s1", operation="organize-pdf")
        jm.submit_job(j1, _work)
        jm.submit_job(j2, _work)

        deadline = time.time() + 10.0
        while time.time() < deadline and (
            j1.status.value not in {"completed", "failed"}
            or j2.status.value not in {"completed", "failed"}
        ):
            time.sleep(0.05)

        assert j1.status.value == "completed"
        assert j2.status.value == "completed"
        assert peak == 1
    finally:
        jm.shutdown()


def test_forwarded_proto_middleware_preserves_client_ip(tmp_path: Path) -> None:
    """_ForwardedProtoMiddleware updates scheme safely without mutating scope['client']."""
    cloud_app = create_app(_cloud_settings(tmp_path / "cloud"))

    @cloud_app.get("/api/v1/_test_scheme")
    async def _scheme_cloud(req: Request):
        return {
            "scheme": req.url.scheme,
            "client": req.client.host if req.client else None,
        }

    with TestClient(cloud_app, client=("10.20.30.40", 54321)) as client:
        r1 = client.get("/api/v1/_test_scheme", headers={"X-Forwarded-Proto": "https"})
        assert r1.status_code == 200
        assert r1.json() == {"scheme": "https", "client": "10.20.30.40"}

        # Multi-hop X-Forwarded-Proto takes rightmost trusted edge hop
        r2 = client.get(
            "/api/v1/_test_scheme",
            headers={"X-Forwarded-Proto": "http, https"},
        )
        assert r2.json() == {"scheme": "https", "client": "10.20.30.40"}

        # Malformed/unexpected scheme values are ignored completely
        r3 = client.get(
            "/api/v1/_test_scheme",
            headers={"X-Forwarded-Proto": "javascript"},
        )
        assert r3.json() == {"scheme": "http", "client": "10.20.30.40"}

    # Local mode (trust_proxy_headers=False) ignores X-Forwarded-Proto completely
    local_app = create_app(
        Settings(env="test", deployment_mode="local", temp_dir=str(tmp_path / "local"))
    )

    @local_app.get("/api/v1/_test_scheme")
    async def _scheme_local(req: Request):
        return {"scheme": req.url.scheme}

    with TestClient(local_app) as client:
        rl = client.get("/api/v1/_test_scheme", headers={"X-Forwarded-Proto": "https"})
        assert rl.status_code == 200
        assert rl.json() == {"scheme": "http"}


def test_live_uvicorn_no_proxy_headers_blocks_xff_spoofing(tmp_path: Path) -> None:
    """Real Uvicorn process with --no-proxy-headers preserves socket peer under spoofed XFF."""
    import os
    import socket
    import subprocess
    import sys
    import time

    import httpx2

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    env = os.environ.copy()
    env.update(
        {
            "DOCMORPH_ENV": "production",
            "DOCMORPH_DEPLOYMENT_MODE": "cloud",
            "DOCMORPH_TEMP_DIR": str(tmp_path / "rt"),
            "DOCMORPH_ALLOWED_HOSTS": "127.0.0.1,localhost",
            "DOCMORPH_CORS_ORIGINS": f"http://127.0.0.1:{port}",
            "DOCMORPH_TRUST_PROXY_HEADERS": "true",
            "DOCMORPH_TRUSTED_PROXY_HOPS": "0",
            "DOCMORPH_RATE_LIMIT_ENABLED": "true",
            "DOCMORPH_RATE_LIMIT_UPLOADS_PER_MINUTE": "2",
            "DOCMORPH_ENABLE_PROXY_DIAGNOSTICS": "true",
            "DOCMORPH_DIAG_TOKEN": "phase7g-test-diag-token",
            "DOCMORPH_COOKIE_SECURE": "false",
        }
    )

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--workers",
            "1",
            "--no-proxy-headers",
        ],
        cwd=str(Path(__file__).resolve().parents[1]),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        with httpx2.Client(timeout=5.0, trust_env=False) as client:
            ready = False
            last_err = ""
            deadline = time.time() + 15.0
            while time.time() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"Uvicorn exited early: {proc.stderr.read()}")
                try:
                    resp_h = client.get(f"{base}/api/v1/health")
                    if resp_h.status_code == 200:
                        ready = True
                        break
                    last_err = f"status={resp_h.status_code} body={resp_h.text[:120]}"
                except httpx2.HTTPError as exc:
                    last_err = repr(exc)
                    time.sleep(0.15)
            assert ready, f"Live Uvicorn server failed to become healthy ({last_err})"

            # Without True-Client-IP/CF-Connecting-IP, spoofed XFF MUST NOT alter selected_source
            diag = client.get(
                f"{base}/api/v1/diagnostics/proxy",
                headers={
                    "X-DocMorph-Diag-Token": "phase7g-test-diag-token",
                    "X-Forwarded-For": "203.0.113.10, 198.51.100.2",
                    "X-Forwarded-Proto": "https",
                },
            )
            assert diag.status_code == 200
            dj = diag.json()
            assert dj["selected_source"] == "socket"
            assert dj["forwarded_proto"] == "https"
            assert dj["xff_hop_count"] == 2

            # Rotating spoofed XFF WITHOUT edge headers MUST hit 429 on request #3
            statuses = []
            for idx in range(3):
                resp = client.post(
                    f"{base}/api/v1/uploads/init",
                    json={"filename": "a.txt", "size_bytes": 10, "total_chunks": 1},
                    headers={"X-Forwarded-For": f"203.0.113.{idx + 1}"},
                )
                statuses.append(resp.status_code)
            assert statuses == [200, 200, 429], statuses

            # Distinct trusted edge header (True-Client-IP) uses its own rate-limit bucket
            edge_resp = client.post(
                f"{base}/api/v1/uploads/init",
                json={"filename": "b.txt", "size_bytes": 10, "total_chunks": 1},
                headers={"True-Client-IP": "198.51.100.77"},
            )
            assert edge_resp.status_code == 200
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
