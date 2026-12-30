"""Phase 5 security & QA tests: ZIP bombs, macros, traversal, headers & session isolation."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from app.config import Settings
from app.core.exceptions import ValidationError
from app.core.security import validate_docx_archive_safety, validate_file_extension
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path):
    test_settings = Settings(
        env="test",
        temp_dir=str(tmp_path / "docmorph_runtime"),
        cors_origins="http://localhost:5173",
        max_workers=2,
    )
    app = create_app(test_settings)
    with TestClient(app) as c:
        yield c


def _build_zip(tmp_path: Path, name: str, entries: list[tuple[str, bytes]]) -> Path:
    path = tmp_path / name
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for member, data in entries:
            zf.writestr(member, data)
    return path


def test_docx_zip_bomb_ratio_blocked(tmp_path: Path) -> None:
    # 2 MiB of zeros compresses > 900x -> exceeds safe 100x ratio
    bomb = _build_zip(tmp_path, "bomb.docx", [("word/document.xml", b"\x00" * (2 * 1024 * 1024))])
    with pytest.raises(ValidationError) as exc:
        validate_docx_archive_safety(bomb)
    assert exc.value.code == "ZIP_BOMB_BLOCKED"


def test_docx_macro_vbaproject_blocked(tmp_path: Path) -> None:
    macro = _build_zip(
        tmp_path,
        "macro.docx",
        [("word/document.xml", b"<doc/>"), ("word/vbaProject.bin", b"dummy")],
    )
    with pytest.raises(ValidationError) as exc:
        validate_docx_archive_safety(macro)
    assert exc.value.code == "MACROS_BLOCKED"


def test_docx_zip_path_traversal_entry_blocked(tmp_path: Path) -> None:
    trav = _build_zip(tmp_path, "trav.docx", [("../evil.txt", b"payload")])
    with pytest.raises(ValidationError) as exc:
        validate_docx_archive_safety(trav)
    assert exc.value.code == "UNSAFE_ARCHIVE"


def test_security_headers_present_on_api_responses(client: TestClient) -> None:
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "SAMEORIGIN"
    assert res.headers.get("referrer-policy") == "no-referrer"
    assert "camera=()" in (res.headers.get("permissions-policy") or "")


@pytest.mark.parametrize(
    "bad_name",
    [
        "doc.docm",
        "tmpl.dotm",
        "book.xlsm",
        "deck.pptm",
        "x.svg",
        "a.html",
        "s.js",
        "r.ps1",
        "b.exe",
    ],
)
def test_macro_and_script_extensions_rejected(bad_name: str) -> None:
    with pytest.raises(ValidationError) as exc:
        validate_file_extension(bad_name)
    assert exc.value.code == "UNSUPPORTED_FILE_TYPE"


def test_cross_session_document_access_blocked(client: TestClient) -> None:
    content = b"Hello private synthetic note"
    init = client.post(
        "/api/v1/uploads/init",
        json={"filename": "note.txt", "size_bytes": len(content), "total_chunks": 1},
    )
    assert init.status_code == 200
    uid = init.json()["upload_id"]
    client.put(f"/api/v1/uploads/{uid}/chunks/0", content=content).raise_for_status()
    doc = client.post(f"/api/v1/uploads/{uid}/complete").json()

    # Different session cookie must receive 403 FORBIDDEN.
    # Clear existing cookie jar first because httpx2 retains domain-scoped cookies
    # when setting a cookie without a matching domain.
    client.cookies.clear()
    client.cookies.set("docmorph_session", "ses_attacker_other_session")
    res_info = client.get(f"/api/v1/documents/{doc['document_id']}/info")
    assert res_info.status_code == 403
    res_del = client.delete(f"/api/v1/documents/{doc['document_id']}")
    assert res_del.status_code == 403


def test_untrusted_host_header_rejected(client: TestClient) -> None:
    res = client.get("/api/v1/capabilities", headers={"Host": "evil.example.com"})
    assert res.status_code == 400
    assert client.get("/", headers={"Host": "evil.example.com"}).status_code == 400


def test_disallowed_cors_origin_not_reflected(client: TestClient) -> None:
    res = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://attacker.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res.headers.get("access-control-allow-origin") != "https://attacker.example.com"
    assert res.headers.get("access-control-allow-origin") != "*"
