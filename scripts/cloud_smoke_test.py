#!/usr/bin/env python3
"""Constrained Docker smoke test for DocMorph Phase 7C (stdlib only).

Drives a running DocMorph cloud-mode container over localhost using synthetic
fixtures generated strictly inside the container (zero real user documents).
Records latency, peak container memory (via `docker stats`), OOM status,
orphan subprocess checks, security checks, and all 12 tool smoke tests.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def _run_cmd(args: list[str], *, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, shell=False, capture_output=True, text=True, timeout=timeout, check=False
    )


def _parse_mem_mb(raw: str) -> float:
    """Parse docker stats memory string such as '142.3MiB / 512MiB' -> 142.3."""
    first = raw.split("/")[0].strip()
    m = re.match(r"([0-9.]+)\s*([KMG]?i?B)", first, flags=re.IGNORECASE)
    if not m:
        return 0.0
    val = float(m.group(1))
    unit = m.group(2).lower()
    if unit in {"b"}:
        return val / (1024 * 1024)
    if unit in {"kb", "kib"}:
        return val / 1024
    if unit in {"gb", "gib"}:
        return val * 1024
    return val


class MemorySampler:
    """Background thread sampling `docker stats` memory usage during each check."""

    def __init__(self, container: str) -> None:
        self.container = container
        self.peak_mb = 0.0
        self.last_mb = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _sample_once(self) -> float:
        res = _run_cmd(
            ["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", self.container],
            timeout=10,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return self.last_mb
        mb = _parse_mem_mb(res.stdout.strip())
        self.last_mb = mb
        if mb > self.peak_mb:
            self.peak_mb = mb
        return mb

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._sample_once()
            except Exception:
                pass
            self._stop.wait(0.75)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def reset_peak(self) -> float:
        val = self._sample_once()
        self.peak_mb = val
        return val


class HttpSession:
    """Minimal stdlib HTTP client that preserves Secure cookies over localhost HTTP tests."""

    def __init__(self, base_url: str, client_ip: str = "198.51.100.10") -> None:
        self.base_url = base_url.rstrip("/")
        self.client_ip = client_ip
        self.cookie_header = ""
        self.last_set_cookie = ""
        self.created_job_ids: list[str] = []

    def request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 120.0,
    ) -> tuple[int, dict[str, str], bytes]:
        url = f"{self.base_url}{path}"
        hdrs: dict[str, str] = {}
        if self.client_ip:
            hdrs["True-Client-IP"] = self.client_ip
        if self.cookie_header:
            hdrs["Cookie"] = self.cookie_header
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                resp_hdrs = {k.lower(): v for k, v in resp.headers.items()}
                sc = resp_hdrs.get("set-cookie", "")
                if sc and "docmorph_session=" in sc:
                    self.last_set_cookie = sc
                    self.cookie_header = sc.split(";", 1)[0]
                return resp.status, resp_hdrs, raw
        except urllib.error.HTTPError as err:
            raw = err.read()
            resp_hdrs = {k.lower(): v for k, v in err.headers.items()}
            return err.code, resp_hdrs, raw

    def get_json(self, path: str, **kwargs: Any) -> tuple[int, dict[str, str], dict[str, Any]]:
        status, hdrs, raw = self.request("GET", path, **kwargs)
        return status, hdrs, json.loads(raw.decode("utf-8") or "{}")

    def post_json(
        self, path: str, payload: dict[str, Any], **kwargs: Any
    ) -> tuple[int, dict[str, str], dict[str, Any]]:
        status, hdrs, raw = self.request("POST", path, json_body=payload, **kwargs)
        return status, hdrs, json.loads(raw.decode("utf-8") or "{}")

    def upload_bytes(self, filename: str, data: bytes) -> dict[str, Any]:
        status, _h, init = self.post_json(
            "/api/v1/uploads/init",
            {"filename": filename, "size_bytes": len(data), "total_chunks": 1},
        )
        if status != 200:
            raise AssertionError(f"upload init failed ({status}): {init}")
        uid = init["upload_id"]
        c_status, _ch, c_raw = self.request(
            "PUT",
            f"/api/v1/uploads/{uid}/chunks/0",
            body=data,
            headers={"Content-Type": "application/octet-stream"},
        )
        if c_status != 200:
            raise AssertionError(f"chunk upload failed ({c_status}): {c_raw.decode('utf-8', 'replace')}")
        d_status, _dh, doc = self.post_json(f"/api/v1/uploads/{uid}/complete", {})
        if d_status != 200:
            raise AssertionError(f"upload complete failed ({d_status}): {doc}")
        return doc

    def wait_job(self, job_id: str, timeout: float = 180.0) -> dict[str, Any]:
        """Poll job status at a gentle backoff interval, honoring bounded HTTP 429 Retry-After."""
        if job_id not in self.created_job_ids:
            self.created_job_ids.append(job_id)
        deadline = time.time() + timeout
        delay = 2.0
        rate_limit_retries = 0
        max_rate_limit_retries = 6
        while time.time() < deadline:
            status, hdrs, data = self.get_json(f"/api/v1/jobs/{job_id}")
            if status == 429:
                rate_limit_retries += 1
                if rate_limit_retries > max_rate_limit_retries:
                    raise AssertionError(
                        f"job poll exhausted {max_rate_limit_retries} HTTP 429 retries: {data}"
                    )
                raw_ra = hdrs.get("retry-after", "")
                try:
                    wait_sec = max(1, min(30, int(raw_ra)))
                except ValueError:
                    wait_sec = min(30, 2 ** rate_limit_retries)
                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                time.sleep(min(wait_sec, remaining))
                continue
            if status != 200:
                raise AssertionError(f"job poll failed ({status}): {data}")
            rate_limit_retries = 0
            if data.get("status") in {"completed", "failed", "cancelled", "expired"}:
                return data
            time.sleep(delay)
            delay = min(4.0, delay + 0.5)
        raise TimeoutError(f"Job {job_id} did not finish within {timeout}s")


def _generate_synthetic_fixtures(container: str, out_dir: Path) -> dict[str, bytes]:
    """Generate minimal synthetic fixtures using libraries already inside the container."""
    gen_code = r"""
import io, json, base64
import pymupdf
from docx import Document
from PIL import Image

out = {}

# 1. Text PDF (3 pages, date + target name)
pdf = pymupdf.open()
for i in range(3):
    pg = pdf.new_page(width=595, height=842)
    pg.insert_text((72, 100), f"Student: Rahul Sharma | Date: 25/12/2026 | Page {i+1}", fontsize=12)
out["sample.pdf"] = pdf.tobytes()
pdf.close()

# 2. High-res deterministic PNG for OCR ("DocMorph OCR 2026")
ocr_pdf = pymupdf.open()
pg = ocr_pdf.new_page(width=680, height=120)
pg.insert_text((28, 76), "DocMorph OCR 2026", fontsize=44, fontname="helv", color=(0, 0, 0))
pix = pg.get_pixmap(matrix=pymupdf.Matrix(2.0, 2.0), alpha=False)
im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
buf = io.BytesIO()
im.save(buf, format="PNG", dpi=(300, 300))
out["ocr.png"] = buf.getvalue()
ocr_pdf.close()

# 3. Scanned-only PDF containing ocr.png
sp = pymupdf.open()
spg = sp.new_page(width=680, height=200)
spg.insert_image(pymupdf.Rect(0, 40, 680, 160), stream=out["ocr.png"])
out["scanned.pdf"] = sp.tobytes()
sp.close()

# 4. PDF with embedded raster image (for compress + extract images)
img_pdf = pymupdf.open()
ipg = img_pdf.new_page(width=595, height=842)
ipg.insert_text((72, 60), "Image test PDF", fontsize=12)
big_im = Image.new("RGB", (600, 400), color=(99, 102, 241))
ibuf = io.BytesIO()
big_im.save(ibuf, format="PNG")
ipg.insert_image(pymupdf.Rect(72, 100, 372, 300), stream=ibuf.getvalue())
out["image_pdf.pdf"] = img_pdf.tobytes()
img_pdf.close()

# 5. DOCX sample
wd = Document()
wd.add_heading("DocMorph Cloud Fixture", level=1)
wd.add_paragraph("Student: Rahul Sharma | Roll: 2400112001")
wd.sections[0].header.paragraphs[0].text = "Header - Rahul Sharma"
dbuf = io.BytesIO()
wd.save(dbuf)
out["sample.docx"] = dbuf.getvalue()

# 6. Unicode TXT (English + Hindi + Gujarati)
out["unicode.txt"] = "DocMorph Cloud Test\nनमस्ते भारत\nનમસ્તે ગુજરાત\n".encode("utf-8")

# 7. Crafted signed 32-bit mode-I TIFF (CVE-2026-137940 defense-in-depth fixture)
bad_tiff = Image.new("I", (4, 4))
bad_tiff.putpixel((0, 0), -2147483648)
tbuf = io.BytesIO()
bad_tiff.save(tbuf, format="TIFF")
out["bad_mode_i.tiff"] = tbuf.getvalue()

print(json.dumps({k: base64.b64encode(v).decode("ascii") for k, v in out.items()}))
"""
    import base64

    res = _run_cmd(["docker", "exec", container, "python", "-c", gen_code], timeout=60)
    if res.returncode != 0:
        raise RuntimeError(f"Fixture generation failed: {res.stderr}")
    payload = json.loads(res.stdout)
    fixtures: dict[str, bytes] = {}
    for name, b64 in payload.items():
        raw = base64.b64decode(b64)
        (out_dir / name).write_bytes(raw)
        fixtures[name] = raw
    return fixtures


def _inspect_pdf_in_container(container: str, pdf_bytes: bytes) -> dict[str, Any]:
    """Open downloaded PDF bytes via PyMuPDF inside the container and return pages/text."""
    code = (
        "import json, sys, pymupdf\n"
        "raw = sys.stdin.buffer.read()\n"
        "doc = pymupdf.open(stream=raw, filetype='pdf')\n"
        "try:\n"
        "    pages = [doc[i].get_text('text') for i in range(doc.page_count)]\n"
        "    print(json.dumps({'page_count': doc.page_count, 'pages': pages}))\n"
        "finally:\n"
        "    doc.close()\n"
    )
    res = subprocess.run(
        ["docker", "exec", "-i", container, "python", "-c", code],
        input=pdf_bytes,
        shell=False,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"PDF inspection failed: {res.stderr.decode('utf-8', 'replace')}"
        )
    return json.loads(res.stdout.decode("utf-8"))


def _check_oom(container: str) -> bool:
    res = _run_cmd(
        ["docker", "inspect", "--format", "{{.State.OOMKilled}}", container], timeout=10
    )
    return res.stdout.strip().lower() == "true"


def _check_orphans(container: str) -> dict[str, list[dict[str, Any]]]:
    """Scan /proc excluding self and parent; separate live orphans from zombies."""
    code = (
        "import json, os, pathlib\n"
        "self_pids = {os.getpid(), os.getppid(), 1}\n"
        "live, zombies = [], []\n"
        "for p in pathlib.Path('/proc').iterdir():\n"
        "    if not p.name.isdigit():\n"
        "        continue\n"
        "    pid = int(p.name)\n"
        "    if pid in self_pids:\n"
        "        continue\n"
        "    try:\n"
        "        raw_cmd = (p / 'cmdline').read_bytes().replace(b'\\x00', b' ').decode('utf-8', 'replace').strip()\n"
        "        stat_txt = (p / 'stat').read_text(encoding='utf-8', errors='replace')\n"
        "        rparen = stat_txt.rfind(')')\n"
        "        fields = stat_txt[rparen + 2:].split()\n"
        "        state = fields[0]\n"
        "        ppid = int(fields[1])\n"
        "        pgid = int(fields[2])\n"
        "    except OSError:\n"
        "        continue\n"
        "    entry = {'pid': pid, 'ppid': ppid, 'pgid': pgid, 'state': state, 'cmd': raw_cmd[:120]}\n"
        "    if state == 'Z':\n"
        "        zombies.append(entry)\n"
        "    elif any(k in raw_cmd.lower() for k in ('soffice', 'tesseract')):\n"
        "        live.append(entry)\n"
        "print(json.dumps({'live': live, 'zombies': zombies}))\n"
    )
    res = _run_cmd(["docker", "exec", container, "python", "-c", code], timeout=15)
    if res.returncode != 0:
        return {"live": [{"error": res.stderr.strip()}], "zombies": []}
    return json.loads(res.stdout)


def _check_temp_breakdown(container: str) -> dict[str, dict[str, int]]:
    """Return file counts and byte totals under uploads/, documents/, and jobs/."""
    code = (
        "import json, pathlib\n"
        "root = pathlib.Path('/tmp/docmorph_runtime')\n"
        "out = {}\n"
        "for sub in ('uploads', 'documents', 'jobs'):\n"
        "    d = root / sub\n"
        "    if not d.exists():\n"
        "        out[sub] = {'files': 0, 'bytes': 0}\n"
        "        continue\n"
        "    files = [f for f in d.rglob('*') if f.is_file()]\n"
        "    out[sub] = {'files': len(files), 'bytes': sum(f.stat().st_size for f in files)}\n"
        "out['total'] = {'files': sum(v['files'] for v in out.values()), 'bytes': sum(v['bytes'] for v in out.values())}\n"
        "print(json.dumps(out))\n"
    )
    res = _run_cmd(["docker", "exec", container, "python", "-c", code], timeout=15)
    if res.returncode != 0:
        return {"total": {"files": -1, "bytes": -1}}
    return json.loads(res.stdout)


def _write_summary(report: dict[str, Any], json_out: Path) -> None:
    json_out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    orphans = report["orphans_after"]
    live_orphans = orphans.get("live", [])
    zombies = orphans.get("zombies", [])
    lines = [
        "# DocMorph Cloud Validation Report (512 MB RAM / 0.1 CPU)",
        "",
        f"- **Startup time:** `{report['startup_seconds']}s`",
        f"- **Non-root UID:** `{report['container_uid']}`",
        f"- **Baseline memory:** `{report['baseline_mem_mb']:.1f} MiB`",
        f"- **Peak memory:** `{report['overall_peak_mem_mb']:.1f} MiB` / `512 MiB`",
        f"- **OOM killed:** `{report['oom_killed']}`",
        f"- **Live orphaned subprocesses (`soffice`/`tesseract`):** `{len(live_orphans)}`",
        f"- **Zombie processes (`State: Z`):** `{len(zombies)}`",
        f"- **Temp dir before explicit cleanup:** `{report['temp_before_cleanup']}`",
        f"- **Temp dir after explicit cleanup:** `{report['temp_after_cleanup']}`",
        "",
        "| Check | Status | Duration (s) | Peak Mem (MiB) | Detail |",
        "| :--- | :--- | ---: | ---: | :--- |",
    ]
    for item in report["checks"]:
        status_badge = "PASS" if item["passed"] else "FAIL"
        lines.append(
            f"| {item['name']} | **{status_badge}** | {item['duration_s']:.2f} | "
            f"{item['peak_mem_mb']:.1f} | {item['detail']} |"
        )
    if live_orphans or zombies:
        lines.extend(["", "### Remaining Processes", f"```json\n{json.dumps(orphans, indent=2)}\n```"])
    summary_text = "\n".join(lines) + "\n"
    print(summary_text)
    gh_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if gh_summary:
        with open(gh_summary, "a", encoding="utf-8") as fh:
            fh.write(summary_text)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:10000")
    parser.add_argument("--container", default="docmorph-cloud-test")
    parser.add_argument("--report", default="cloud-smoke-results.json")
    args = parser.parse_args()

    sampler = MemorySampler(args.container)
    checks: list[dict[str, Any]] = []
    report: dict[str, Any] = {
        "startup_seconds": 0.0,
        "container_uid": "",
        "baseline_mem_mb": 0.0,
        "overall_peak_mem_mb": 0.0,
        "oom_killed": False,
        "orphans_after": [],
        "temp_bytes_after": -1,
        "checks": checks,
    }

    def record(name: str, fn) -> None:
        base_peak = sampler.reset_peak()
        t0 = time.monotonic()
        try:
            detail = fn() or "ok"
            passed = True
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"
            passed = False
        dur = time.monotonic() - t0
        peak = max(base_peak, sampler.peak_mb)
        checks.append(
            {
                "name": name,
                "passed": passed,
                "duration_s": round(dur, 2),
                "peak_mem_mb": round(peak, 1),
                "detail": str(detail).replace("\n", " ")[:180],
            }
        )
        status_str = "PASS" if passed else "FAIL"
        print(f"[{status_str}] {name} ({dur:.2f}s, peak {peak:.1f} MiB) -> {detail}")

    # 1. Wait for container health endpoint (up to 120s on 0.1 CPU)
    t_start = time.monotonic()
    s_boot = HttpSession(args.base_url, client_ip="198.51.100.1")
    healthy = False
    while time.monotonic() - t_start < 120.0:
        try:
            st, _h, body = s_boot.get_json("/api/v1/health", timeout=5)
            if st == 200 and body.get("status") == "ok":
                assert set(body.keys()) == {"status", "app", "version"}, f"Unexpected cloud health keys: {sorted(body.keys())}"
                healthy = True
                break
        except Exception:
            pass
        time.sleep(1.0)
    report["startup_seconds"] = round(time.monotonic() - t_start, 2)
    if not healthy:
        print("FATAL: Container failed to become healthy within 120s", file=sys.stderr)
        report["oom_killed"] = _check_oom(args.container)
        _write_summary(report, Path(args.report))
        return 1

    # 2. Verify non-root UID & baseline memory
    uid_res = _run_cmd(["docker", "exec", args.container, "id", "-u"], timeout=10)
    report["container_uid"] = uid_res.stdout.strip()
    sampler.start()
    report["baseline_mem_mb"] = round(sampler.reset_peak(), 1)

    with tempfile.TemporaryDirectory() as tmpdir:
        fixtures = _generate_synthetic_fixtures(args.container, Path(tmpdir))

        # Use distinct client IPs per batch so production default rate limits stay active
        s_infra = HttpSession(args.base_url, client_ip="198.51.100.2")
        s_tools_a = HttpSession(args.base_url, client_ip="198.51.100.3")
        s_tools_b = HttpSession(args.base_url, client_ip="198.51.100.4")
        s_tools_c = HttpSession(args.base_url, client_ip="198.51.100.5")
        s_sec = HttpSession(args.base_url, client_ip="198.51.100.6")
        s_rl = HttpSession(args.base_url, client_ip="198.51.100.7")

        def chk_non_root():
            assert report["container_uid"] not in {"", "0"}, f"running as root: {report['container_uid']}"
            return f"uid={report['container_uid']}"

        def chk_spa_and_headers():
            st, hdrs, raw = s_infra.request("GET", "/")
            assert st == 200 and b"DocMorph" in raw
            assert "strict-transport-security" in hdrs
            csp = hdrs.get("content-security-policy", "")
            assert "worker-src 'self' blob:" in csp and "default-src 'self'" in csp
            st_spa, _h2, raw_spa = s_infra.request("GET", "/tools/smart-replace")
            assert st_spa == 200 and b"<!doctype html>" in raw_spa.lower()
            st_404, _h3, body_404 = s_infra.get_json("/api/v1/does-not-exist")
            assert st_404 == 404 and body_404.get("code") == "NOT_FOUND"
            for doc_path in ("/docs", "/docs/", "/docs/oauth2-redirect", "/redoc", "/openapi.json"):
                st_d, _hd, raw_d = s_infra.request("GET", doc_path)
                assert st_d == 404, f"{doc_path} should be 404 in cloud mode (got {st_d}, body={raw_d[:120]!r})"
                assert b"<!doctype html>" not in raw_d.lower(), f"{doc_path} leaked SPA index.html"
            st_diag, _hdiag, _bdiag = s_infra.request("GET", "/api/v1/diagnostics/proxy")
            assert st_diag == 404, f"/api/v1/diagnostics/proxy should be disabled by default (got {st_diag})"
            return "SPA+HSTS+CSP+disabled docs/diag 404 OK"

        def chk_caps_and_langs():
            st, _h, caps = s_infra.get_json("/api/v1/capabilities")
            assert st == 200 and caps["deployment_mode"] == "cloud"
            tess = caps["dependencies"]["external"]["tesseract"]
            lo = caps["dependencies"]["external"]["libreoffice"]
            assert tess["available"] is True, "Tesseract missing"
            assert lo["available"] is True, "LibreOffice missing"
            langs = set(tess.get("languages", []))
            for req_lang in ("eng", "hin", "guj"):
                assert req_lang in langs, f"Missing OCR pack {req_lang} (have {sorted(langs)})"
            return f"langs={sorted(langs)}"

        def chk_posix_killpg():
            code = (
                "import os, pathlib, subprocess, sys, time\n"
                "from app.core.security import run_safe_subprocess\n"
                "def proc_state(pid):\n"
                "    p = pathlib.Path(f'/proc/{pid}/stat')\n"
                "    if not p.exists():\n"
                "        return None\n"
                "    txt = p.read_text(encoding='utf-8', errors='replace')\n"
                "    rp = txt.rfind(')')\n"
                "    f = txt[rp + 2:].split()\n"
                "    return {'state': f[0], 'ppid': int(f[1]), 'pgid': int(f[2])}\n"
                "pid1_cmd = pathlib.Path('/proc/1/cmdline').read_bytes().replace(b'\\x00', b' ').decode('utf-8', 'replace').strip()\n"
                "script = 'import subprocess, sys, time; "
                "c = subprocess.Popen([sys.executable, \"-c\", \"import time; time.sleep(30)\"]); "
                "print(c.pid, flush=True); time.sleep(30)'\n"
                "try:\n"
                "    run_safe_subprocess([sys.executable, '-c', script], timeout=3)\n"
                "    raise RuntimeError('Expected TimeoutExpired')\n"
                "except subprocess.TimeoutExpired as exc:\n"
                "    lines = [ln.strip() for ln in (exc.output or '').splitlines() if ln.strip()]\n"
                "    if not lines:\n"
                "        raise RuntimeError(f'No grandchild PID emitted before timeout; stdout={exc.output!r} stderr={exc.stderr!r} pid1={pid1_cmd!r}')\n"
                "    cpid = int(lines[0])\n"
                "    info = proc_state(cpid)\n"
                "    deadline = time.time() + 3.0\n"
                "    while info is not None and time.time() < deadline:\n"
                "        time.sleep(0.15)\n"
                "        info = proc_state(cpid)\n"
                "    if info is not None:\n"
                "        raise RuntimeError(f'Grandchild pid={cpid} still present after killpg+3s: {info} pid1={pid1_cmd!r}')\n"
                "    print(f'TIMEOUT_KILLED_REAPED_OK cpid={cpid} pid1={pid1_cmd}')\n"
            )
            r = _run_cmd(["docker", "exec", args.container, "python", "-c", code], timeout=30)
            assert r.returncode == 0 and "TIMEOUT_KILLED_REAPED_OK" in r.stdout, (
                f"rc={r.returncode} stdout={r.stdout!r} stderr={r.stderr!r}"
            )
            return r.stdout.strip().splitlines()[-1]

        record("Security: Non-root user", chk_non_root)
        record("Infra: Same-origin SPA, HSTS, CSP & disabled /docs", chk_spa_and_headers)
        record("Deps: LibreOffice + Tesseract (eng/hin/guj)", chk_caps_and_langs)
        record("Security: POSIX process-group timeout cleanup", chk_posix_killpg)

        # Upload shared synthetic fixtures cleanly
        doc_pdf_a = s_tools_a.upload_bytes("sample.pdf", fixtures["sample.pdf"])
        doc_docx_a = s_tools_a.upload_bytes("sample.docx", fixtures["sample.docx"])
        doc_ocr_a = s_tools_a.upload_bytes("ocr.png", fixtures["ocr.png"])
        doc_scan_a = s_tools_a.upload_bytes("scanned.pdf", fixtures["scanned.pdf"])
        doc_imgpdf_b = s_tools_b.upload_bytes("image_pdf.pdf", fixtures["image_pdf.pdf"])
        doc_pdf_b = s_tools_b.upload_bytes("sample.pdf", fixtures["sample.pdf"])
        doc_docx_b = s_tools_b.upload_bytes("sample.docx", fixtures["sample.docx"])
        doc_uni_c = s_tools_c.upload_bytes("unicode.txt", fixtures["unicode.txt"])
        doc_pdf_c = s_tools_c.upload_bytes("sample.pdf", fixtures["sample.pdf"])
        doc_docx_c = s_tools_c.upload_bytes("sample.docx", fixtures["sample.docx"])

        def chk_secure_cookie_and_isolation():
            assert "secure" in s_tools_a.last_set_cookie.lower(), f"Missing Secure flag: {s_tools_a.last_set_cookie}"
            assert "httponly" in s_tools_a.last_set_cookie.lower()
            st_x, _h, _b = s_sec.get_json(f"/api/v1/documents/{doc_pdf_a['document_id']}/info")
            assert st_x == 403, f"Cross-session access returned {st_x}"
            st_host, _h2, _b2 = s_sec.request(
                "GET", "/api/v1/capabilities", headers={"Host": "evil.example.com"}
            )
            assert st_host == 400, f"Expected 400 for evil Host on capabilities, got {st_host}"
            # Simulate Render internal health check probe arriving with internal IP Host header
            st_probe, _hp, bp = s_sec.get_json(
                "/api/v1/health", headers={"Host": "10.237.24.252:10000"}
            )
            assert st_probe == 200 and bp.get("status") == "ok", (st_probe, bp)
            st_probe_block, _hpb, _bpb = s_sec.request(
                "GET", "/api/v1/capabilities", headers={"Host": "10.237.24.252:10000"}
            )
            assert st_probe_block == 400, f"Internal IP Host must be blocked on non-health routes (got {st_probe_block})"
            st_chunk, _h3, _b3 = s_sec.post_json(
                "/api/v1/uploads/init",
                {"filename": "big.txt", "size_bytes": 100, "total_chunks": 1},
            )
            assert st_chunk == 200
            uid = _b3["upload_id"]
            st_ov, _h4, _b4 = s_sec.request(
                "PUT", f"/api/v1/uploads/{uid}/chunks/0", body=b"A" * (2 * 1024 * 1024 + 100000)
            )
            assert st_ov == 413, f"Expected 413 on oversized chunk, got {st_ov}"
            s_sec.request("DELETE", f"/api/v1/uploads/{uid}")
            # Verify signed 32-bit mode-I TIFF upload is blocked (CVE-2026-137940 mitigation)
            bad_tiff = fixtures["bad_mode_i.tiff"]
            ti_st, _th, ti_body = s_sec.post_json(
                "/api/v1/uploads/init",
                {"filename": "bad.tiff", "size_bytes": len(bad_tiff), "total_chunks": 1},
            )
            assert ti_st == 200, ti_body
            ti_uid = ti_body["upload_id"]
            s_sec.request("PUT", f"/api/v1/uploads/{ti_uid}/chunks/0", body=bad_tiff)
            tc_st, _tch, tc_body = s_sec.post_json(f"/api/v1/uploads/{ti_uid}/complete", {})
            assert tc_st == 400 and tc_body.get("code") == "UNSAFE_TIFF_FORMAT", (tc_st, tc_body)
            return "Secure+HttpOnly+403+400+413+TIFF-block OK"

        def chk_rate_limit():
            hits = []
            for i in range(12):
                # Rotate a spoofed X-Forwarded-For header on every request to verify
                # True-Client-IP precedence prevents rate-limit bypass on Render/CF.
                st, hdrs, _b = s_rl.post_json(
                    "/api/v1/smart-replace/page-numbers",
                    {
                        "document_id": "nonexistent",
                        "mode": "add",
                        "fmt": "numeric",
                        "start_number": 1,
                        "position": "footer",
                        "alignment": "center",
                        "font_name": "helv",
                        "font_size": 10,
                        "color_hex": "#000000",
                        "skip_first_page": False,
                    },
                    headers={"X-Forwarded-For": f"203.0.113.{i + 1}"},
                )
                hits.append(st)
                if st == 429:
                    ra = hdrs.get("retry-after", "")
                    assert ra.isdigit() and 1 <= int(ra) <= 60, f"Invalid Retry-After: {ra!r}"
                    break
            assert 429 in hits, f"Expected 429 rate limit, got {hits}"
            # Also verify with NO True-Client-IP/CF-Connecting-IP that rotating spoofed XFF
            # cannot bypass rate limiting under Uvicorn --no-proxy-headers.
            s_no_edge = HttpSession(args.base_url, client_ip="")
            no_edge_hits = []
            for i in range(12):
                st2, _hdrs2, _b2 = s_no_edge.post_json(
                    "/api/v1/smart-replace/page-numbers",
                    {
                        "document_id": "nonexistent",
                        "mode": "add",
                        "fmt": "numeric",
                        "start_number": 1,
                        "position": "footer",
                        "alignment": "center",
                        "font_name": "helv",
                        "font_size": 10,
                        "color_hex": "#000000",
                        "skip_first_page": False,
                    },
                    headers={"X-Forwarded-For": f"192.0.2.{i + 1}"},
                )
                no_edge_hits.append(st2)
                if st2 == 429:
                    break
            assert 429 in no_edge_hits, f"Spoofed XFF without edge headers bypassed 429: {no_edge_hits}"
            return f"429 triggered at req {len(hits)} (edge) & {len(no_edge_hits)} (no-edge XFF blocked), Retry-After={ra}s"

        record("Security: Cookie flags, isolation, host & chunk cap", chk_secure_cookie_and_isolation)
        record("Security: Per-IP rate limiting (429)", chk_rate_limit)

        def chk_tool1_smart_replace():
            _s, _h, job = s_tools_a.post_json(
                "/api/v1/smart-replace/workspace/apply",
                {
                    "document_id": doc_pdf_a["document_id"],
                    "text_rules": [{"rule_id": "t1", "find_text": "Rahul Sharma", "replace_text": "Aarav Patel"}],
                    "date_rules": [{"rule_id": "d1", "old_date": "25/12/2026", "new_date": "2027-01-15"}],
                    "excluded_match_ids": [],
                    "page_numbers": {"enabled": True, "mode": "add", "fmt": "numeric", "start_number": 1, "position": "footer", "alignment": "center"},
                },
            )
            fin = s_tools_a.wait_job(job["job_id"])
            assert fin["status"] == "completed", fin
            return "PDF workspace completed"

        def chk_tool2_extract_text():
            _s, _h, j1 = s_tools_a.post_json(
                "/api/v1/extract-text",
                {"document_id": doc_pdf_a["document_id"], "mode": "text_only", "export_format": "txt"},
            )
            f1 = s_tools_a.wait_job(j1["job_id"])
            assert f1["status"] == "completed" and "Rahul Sharma" in f1["metadata"]["preview_text"]
            _s, _h, j2 = s_tools_a.post_json(
                "/api/v1/extract-text",
                {"document_id": doc_scan_a["document_id"], "mode": "text_and_ocr", "export_format": "txt"},
            )
            f2 = s_tools_a.wait_job(j2["job_id"])
            assert f2["status"] == "completed" and "DocMorph" in f2["metadata"]["preview_text"], f2
            return "Mode A + Mode B OCR OK"

        def chk_tool3_ocr_scanner():
            _s, _h, j = s_tools_a.post_json(
                "/api/v1/ocr",
                {"document_ids": [doc_ocr_a["document_id"]], "language": "eng", "export_format": "pdf"},
            )
            fin = s_tools_a.wait_job(j["job_id"])
            assert fin["status"] == "completed" and "DocMorph" in fin["metadata"]["preview_text"], fin
            return "Searchable PDF OCR OK"

        def chk_tool4_remove_pages():
            _s, _h, j = s_tools_a.post_json(
                "/api/v1/remove-pages",
                {"document_id": doc_pdf_a["document_id"], "pages_to_remove": [2]},
            )
            fin = s_tools_a.wait_job(j["job_id"])
            assert fin["status"] == "completed", fin
            meta = fin["metadata"]
            assert meta["original_pages"] == 3, meta
            assert meta["remaining_pages"] == 2, meta
            assert meta["removed_pages"] == [2], meta
            dl_st, _dh, pdf_bytes = s_tools_a.request("GET", f"/api/v1/jobs/{j['job_id']}/download")
            assert dl_st == 200 and pdf_bytes.startswith(b"%PDF-"), f"download status={dl_st}"
            info = _inspect_pdf_in_container(args.container, pdf_bytes)
            assert info["page_count"] == 2, info
            assert "Page 1" in info["pages"][0] and "Page 2" not in info["pages"][0], info
            assert "Page 3" in info["pages"][1] and "Page 2" not in info["pages"][1], info
            return "3p -> 2p verified (Page 1 & Page 3 retained)"

        def chk_tool5_merge():
            _s, _h, j = s_tools_a.post_json(
                "/api/v1/merge",
                {"document_ids": [doc_pdf_a["document_id"], doc_docx_a["document_id"], doc_ocr_a["document_id"]]},
            )
            fin = s_tools_a.wait_job(j["job_id"])
            assert fin["status"] == "completed", fin
            meta = fin["metadata"]
            assert meta["files_merged"] == 3, meta
            assert meta["total_pages"] == 5, meta
            dl_st, _dh, pdf_bytes = s_tools_a.request("GET", f"/api/v1/jobs/{j['job_id']}/download")
            assert dl_st == 200 and pdf_bytes.startswith(b"%PDF-"), f"download status={dl_st}"
            info = _inspect_pdf_in_container(args.container, pdf_bytes)
            assert info["page_count"] == 5, info
            combined_text = "\n".join(info["pages"])
            assert "Page 1" in combined_text and "DocMorph Cloud Fixture" in combined_text, info
            return f"Mixed PDF+DOCX+PNG verified ({info['page_count']}p)"

        def chk_tool6_split():
            _s, _h, j = s_tools_b.post_json(
                "/api/v1/split",
                {"document_id": doc_pdf_b["document_id"], "mode": "every_page"},
            )
            fin = s_tools_b.wait_job(j["job_id"])
            assert fin["status"] == "completed", fin
            assert fin["metadata"]["output_files_count"] == 3, fin
            assert fin["metadata"]["is_zip"] is True, fin
            return f"files={fin['metadata']['output_files_count']} (ZIP)"

        def chk_tool7_convert_all():
            _s, _h, j_uni = s_tools_c.post_json(
                "/api/v1/convert",
                {"document_ids": [doc_uni_c["document_id"]], "target_format": "pdf"},
            )
            f_uni = s_tools_c.wait_job(j_uni["job_id"])
            assert f_uni["status"] == "completed", f_uni
            assert f_uni["metadata"].get("render_engine") == "libreoffice_unicode", f_uni

            _s, _h, j_p2d = s_tools_c.post_json(
                "/api/v1/convert",
                {"document_ids": [doc_pdf_c["document_id"]], "target_format": "docx"},
            )
            f_p2d = s_tools_c.wait_job(j_p2d["job_id"])
            assert f_p2d["status"] == "completed", f_p2d

            _s, _h, j_d2p = s_tools_c.post_json(
                "/api/v1/convert",
                {"document_ids": [doc_docx_c["document_id"]], "target_format": "pdf"},
            )
            f_d2p = s_tools_c.wait_job(j_d2p["job_id"])
            assert f_d2p["status"] == "completed", f_d2p
            return "Unicode TXT->PDF + PDF->DOCX + DOCX->PDF OK"

        def chk_tool8_compress():
            _s, _h, j = s_tools_b.post_json(
                "/api/v1/compress",
                {"document_id": doc_imgpdf_b["document_id"], "preset": "balanced"},
            )
            fin = s_tools_b.wait_job(j["job_id"])
            assert fin["status"] == "completed", fin
            return f"out={fin['metadata'].get('output_size_bytes')}B"

        def chk_tool9_organize():
            _s, _h, j = s_tools_b.post_json(
                "/api/v1/organize",
                {"document_id": doc_pdf_b["document_id"], "pages": [{"source_page": 2, "rotation": 90}, {"source_page": None, "rotation": 0}, {"source_page": 1, "rotation": 0}]},
            )
            fin = s_tools_b.wait_job(j["job_id"])
            assert fin["status"] == "completed" and fin["metadata"]["output_pages"] == 3, fin
            return "reorder+rotate+blank OK"

        def chk_tool10_extract_images():
            _s, _h, j = s_tools_b.post_json(
                "/api/v1/extract-images",
                {"document_id": doc_imgpdf_b["document_id"], "min_dimension": 10},
            )
            fin = s_tools_b.wait_job(j["job_id"])
            assert fin["status"] == "completed" and fin["metadata"]["images_count"] >= 1, fin
            return f"images={fin['metadata']['images_count']}"

        def chk_tool11_watermark():
            _s, _h, j = s_tools_b.post_json(
                "/api/v1/watermark",
                {"document_id": doc_pdf_b["document_id"], "kind": "text", "text": "DRAFT", "position": "center"},
            )
            fin = s_tools_b.wait_job(j["job_id"])
            assert fin["status"] == "completed" and fin["metadata"]["pages_watermarked"] == 3, fin
            return "watermark 3p OK"

        def chk_tool12_live_preview():
            st1, _h1, raw1 = s_tools_b.request("GET", f"/api/v1/documents/{doc_pdf_b['document_id']}/preview-pdf")
            assert st1 == 200 and raw1.startswith(b"%PDF-")
            st2, _h2, raw2 = s_tools_b.request("GET", f"/api/v1/documents/{doc_docx_b['document_id']}/preview-pdf")
            assert st2 == 200 and raw2.startswith(b"%PDF-")
            st3, _h3, raw3 = s_tools_b.request("GET", f"/api/v1/documents/{doc_docx_b['document_id']}/preview?page=1&width=240")
            assert st3 == 200 and raw3.startswith(b"\x89PNG")
            return "PDF + DOCX LO preview + PNG thumb OK"

        def chk_simultaneous_serialization():
            def fire_preview():
                return s_tools_c.request("GET", f"/api/v1/documents/{doc_docx_c['document_id']}/preview-pdf")

            def fire_compress():
                _s, _h, j = s_tools_c.post_json(
                    "/api/v1/compress", {"document_id": doc_pdf_c["document_id"], "preset": "low"}
                )
                return s_tools_c.wait_job(j["job_id"])

            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(fire_preview)
                f2 = pool.submit(fire_compress)
                r1 = f1.result(timeout=150)
                r2 = f2.result(timeout=150)
            assert r1[0] in {200, 503}
            assert r2["status"] == "completed", r2
            return f"preview={r1[0]}, compress={r2['status']}"

        record("Tool 1: Smart Replace (PDF unified workspace)", chk_tool1_smart_replace)
        record("Tool 2: Extract Text (Mode A + Mode B OCR)", chk_tool2_extract_text)
        record("Tool 3: OCR Scanner (Searchable PDF)", chk_tool3_ocr_scanner)
        record("Tool 4: Remove Pages (PDF)", chk_tool4_remove_pages)
        record("Tool 5: Merge Files (Mixed PDF+DOCX+PNG)", chk_tool5_merge)
        record("Tool 6: Split PDF (every page ZIP)", chk_tool6_split)
        record("Tool 7: Convert Files (Unicode+PDF2DOCX+LO)", chk_tool7_convert_all)
        record("Tool 8: Compress Files (PDF)", chk_tool8_compress)
        record("Tool 9: Organize PDF (reorder+rotate+blank)", chk_tool9_organize)
        record("Tool 10: Extract Images (PDF)", chk_tool10_extract_images)
        record("Tool 11: Add Watermark (PDF)", chk_tool11_watermark)
        record("Tool 12: Live Preview (PDF + DOCX LO)", chk_tool12_live_preview)
        record("Concurrency: Simultaneous LO preview + job", chk_simultaneous_serialization)

        # Snapshot temp breakdown BEFORE explicit cleanup (expected completed job outputs)
        report["temp_before_cleanup"] = _check_temp_breakdown(args.container)

        # Clean up uploaded docs AND completed jobs explicitly to verify zero leaked temp bytes
        for sess, docs in [
            (s_tools_a, [doc_pdf_a, doc_docx_a, doc_ocr_a, doc_scan_a]),
            (s_tools_b, [doc_imgpdf_b, doc_pdf_b, doc_docx_b]),
            (s_tools_c, [doc_uni_c, doc_pdf_c, doc_docx_c]),
        ]:
            for d in docs:
                sess.request("DELETE", f"/api/v1/documents/{d['document_id']}")
            for jid in sess.created_job_ids:
                sess.request("DELETE", f"/api/v1/jobs/{jid}")

    sampler.stop()
    report["overall_peak_mem_mb"] = round(sampler.peak_mb, 1)
    report["oom_killed"] = _check_oom(args.container)
    report["orphans_after"] = _check_orphans(args.container)
    report["temp_after_cleanup"] = _check_temp_breakdown(args.container)

    temp_after_total = report["temp_after_cleanup"].get("total", {}).get("bytes", -1)
    live_orphans = report["orphans_after"].get("live", [])
    zombies = report["orphans_after"].get("zombies", [])

    def chk_temp_zero():
        assert temp_after_total == 0, f"Leaked temp bytes: {report['temp_after_cleanup']}"
        return f"before={report['temp_before_cleanup'].get('total', {}).get('bytes')}B -> after=0B"

    def chk_no_orphans_or_zombies():
        assert not live_orphans and not zombies, f"Orphans/zombies remain: {report['orphans_after']}"
        return "0 live orphans, 0 zombies"

    record("Cleanup: Temporary storage reclaimed", chk_temp_zero)
    record("Lifecycle: No orphan or zombie subprocesses", chk_no_orphans_or_zombies)

    _write_summary(report, Path(args.report))
    any_fail = any(not c["passed"] for c in checks)
    if any_fail or report["oom_killed"] or live_orphans or zombies or temp_after_total != 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
