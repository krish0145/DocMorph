# Architecture — DocMorph

DocMorph uses a decoupled **React/TypeScript SPA** communicating over REST + SSE with a **FastAPI Python backend** running locally on `127.0.0.1`. No database, Redis, cloud storage, or paid APIs are required.

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Browser["Browser (Localhost:5173)"]
        React["React 18 + TypeScript\n(Router v7, Tailwind, Framer Motion)"]
        PDFJS["PDF.js Local Worker\n(LivePreview, zero CDN)"]
        State["Tool State + Undo/Redo\n(SmartReplace, Organize)"]
    end

    subgraph Backend["FastAPI Backend (Localhost:8000)"]
        MW["Middleware Stack\nTrustedHost -> CORS -> Security Headers"]
        Routes["REST API (/api/v1/*)\nhealth | capabilities | uploads | documents | jobs | tools"]
        Sec["Security Layer\nAllowlist, magic bytes, DOCX ZIP-bomb/macro guard,\nsession cookies (HttpOnly), path-traversal checks"]
        JM["JobManager (ThreadPoolExecutor)\nSSE progress, cooperative cancel & timeout"]
        FM["FileManager & Temp Storage\nTTL cleanup, startup orphan pruning, disk check"]
    end

    subgraph Engines["Processing Engines"]
        DocLibs["In-Process Python\nPyMuPDF | python-docx | ReportLab\npdf2docx | Pillow | OpenCV"]
        Subproc["Isolated Subprocesses (shell=False)\nTesseract OCR (eng/hin/guj) | LibreOffice headless"]
    end

    React <--> MW
    PDFJS <--> MW
    State --> React
    MW --> Routes --> Sec --> FM
    Routes --> JM --> DocLibs
    DocLibs --> FM
    DocLibs -.-> Subproc
```

## 2. Upload, Validation & Processing Pipeline

```mermaid
sequenceDiagram
    participant U as User (Browser)
    participant API as FastAPI
    participant S as Security / FormatManager
    participant FM as FileManager (Disk)
    participant J as JobManager Worker

    U->>API: POST /uploads/init (filename, size, total_chunks)
    API->>S: Validate extension allowlist, size limit, disk space
    API-->>U: upload_id + HttpOnly session cookie
    loop For each chunk
        U->>API: PUT /uploads/{upload_id}/chunks/{index}
        API->>FM: Write chunk atomically (.part.tmp -> .part)
    end
    U->>API: POST /uploads/{upload_id}/complete
    API->>FM: Stream-assemble parts (1 MiB buffer) & delete upload dir
    API->>S: Magic-byte check + DOCX ZIP-bomb/macro scan
    API-->>U: document_id + metadata (page count, scanned flag)
    U->>API: POST /api/v1/<tool>
    API-->>U: job_id (status: queued)
    API->>J: Execute on bounded worker pool
    U->>API: GET /jobs/{job_id}/events (SSE progress)
    J-->>FM: Clean intermediate dirs & write final output
    U->>API: GET /jobs/{job_id}/download (streaming FileResponse)
```

## 3. Unified Smart Replace Pipeline (`smart_replace_workspace.py`)
1. **Single Upload & Shared Session:** Accepts `.pdf`, `.docx`, or `.doc` once; keeps Text Replace, Smart Dates, and Page Numbers pending across tabs with Undo/Redo.
2. **Conflict Detection (`analyze`):** Merges text and date rules, flags duplicate targets or numeric page-number overlaps, and returns match previews plus detected dates.
3. **Deterministic 2-Stage Execution (`apply`):**
   - **Stage 1:** Text Replace + Smart Dates merged into a single non-cascading pass (PDF true content-stream redaction; DOCX full OOXML traversal across body, nested tables, ALL headers/footers, text boxes, SDTs, and hyperlinks).
   - **Stage 2:** Page Number Modification (PDF margin-band redaction; native Word `PAGE`/`NUMPAGES` fields).
4. **Preservation & Cleanup:** Zero effective changes copy the original document **byte-for-byte**. Intermediate `stage1_text/` and `stage2_pages/` folders are deleted immediately in `finally:`.

## 4. Storage Lifecycle & Cleanup
- Every upload, document, and job resides inside an isolated subdirectory under `<temp>/docmorph_runtime/` (override via `DOCMORPH_TEMP_DIR`):
  - `uploads/upl_<token>/` — deleted immediately after upload assembly or cancel.
  - `documents/docdir_<token>/` — holds original source file + cached `_preview.pdf` (deleted on manual remove or `upload_ttl_seconds`).
  - `jobs/job_<token>/` — intermediate folders deleted immediately after output assembly; final output expires after `output_ttl_seconds` (default 30 min).
- Background periodic cleanup skips all active IDs returned by `upload_manager`, `document_store`, and `job_manager`.
- Startup cleanup removes orphaned directories left behind by a previous crash or restart.
- `FileManager.safe_remove_dir()` asserts resolved paths remain strictly inside the managed runtime root.

## 5. Security Boundaries
- **Localhost binding:** Defaults to `127.0.0.1:8000` / `127.0.0.1:5173`.
- **Host & CORS:** `TrustedHostMiddleware` defends against DNS rebinding; explicit CORS allowlist rejects arbitrary origins.
- **Session isolation:** Constant-time `secrets.compare_digest` checks on every document and job endpoint.
- **Untrusted content:** Zero macro execution, zero `eval`/`exec`/`pickle`, `100% shell=False`, isolated LibreOffice `-env:UserInstallation` profiles, and cooperative job timeouts.
- **In-memory registries:** No persistent DB — restarting the backend invalidates old IDs and cleans orphaned temp files.
