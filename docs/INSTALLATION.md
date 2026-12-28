# Installation Guide — DocMorph

This guide covers automated setup, manual setup, optional external tools, and environment configuration.

## 1. System Requirements
- **OS:** Windows 10/11 (verified), Linux, or macOS (scripts provided, not runtime-tested on Unix hosts yet)
- **Python:** `3.12+` (tested with `3.12.10`; required by installed `numpy 2.5.5`)
- **Node.js:** `20+` (`20` or `22+` LTS) with `npm` (tested with `v24.14.0` / `npm 11.9.0`; required by `react-router-dom` v7 & `pdfjs-dist`)
- **Disk space:** ~1.5 GB for virtual environment, `node_modules`, and temporary workspace buffer (recommended minimum 1 GiB free for large files)
- **GPU:** Not required

## 2. Quick Automated Setup

### Windows
Double-click or run from PowerShell/Command Prompt:
```bat
setup.bat
start.bat
```

### Linux / macOS
```bash
chmod +x setup.sh start.sh
./setup.sh
./start.sh
```

Both scripts are safe to run repeatedly, support folder paths containing spaces, avoid unnecessary global installs, and check for Python, Node.js, LibreOffice, and Tesseract OCR.

## 3. Manual Setup

### Backend (FastAPI + Python)
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt
# Optional dev/test/audit tools (includes httpx2 for Starlette TestClient):
pip install -r requirements-dev.txt
```

Start the backend (localhost only by default):
```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend (React + TypeScript + Vite)
```bash
cd frontend
npm ci
npm run dev
```

Open:
- App: http://127.0.0.1:5173/
- Swagger API Docs: http://127.0.0.1:8000/docs

## 4. Optional External Tools

DocMorph works without these binaries for native PDF/DOCX/TXT/image operations, and detects installed tools dynamically via `GET /api/v1/capabilities`.

### Tesseract OCR (recommended)
Required for **OCR Scanner**, **Extract Text Mode B**, and **Searchable PDF**.
- **Windows:** `winget install UB-Mannheim.TesseractOCR`
- **macOS:** `brew install tesseract tesseract-lang`
- **Ubuntu/Debian:** `sudo apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-guj`

**Windows Hindi (`hin`) & Gujarati (`guj`) packs without admin rights:**
If `C:\Program Files\Tesseract-OCR\tessdata` is not writable, place official `tessdata_fast` `.traineddata` files plus `eng.traineddata`, `osd.traineddata`, `pdf.ttf`, `configs/`, and `tessconfigs/` in:
```text
%LOCALAPPDATA%\DocMorph\tessdata
```
DocMorph automatically detects that directory and passes `TESSDATA_PREFIX`.

### LibreOffice (recommended)
Required for **`.doc`/`.docx` Live Preview**, legacy **`.doc` conversion**, page-based Word operations (**Remove Pages**, **Split**, **Organize**, **Watermark**), and **Hindi/Gujarati Unicode `TXT/MD → PDF` shaping**.
- **Windows:** `winget install TheDocumentFoundation.LibreOffice`
- **macOS:** `brew install --cask libreoffice`
- **Ubuntu/Debian:** `sudo apt install libreoffice`

### Ghostscript (optional — not required)
DocMorph ships working **Ghostscript-free** compression via PyMuPDF + Pillow. Ghostscript is not installed by default.

## 5. Environment Variables
Copy `.env.example` to `backend/.env` and/or `frontend/.env` only if you want to override defaults. **Never commit `.env` files.**

Key variables:
- `DOCMORPH_HOST` (default `127.0.0.1`) / `DOCMORPH_PORT` (default `8000`)
- `DOCMORPH_ALLOWED_HOSTS` (default `127.0.0.1,localhost,testserver`)
- `DOCMORPH_CORS_ORIGINS` (default `http://localhost:5173,http://127.0.0.1:5173`)
- `DOCMORPH_MAX_FILE_SIZE_BYTES` (default `524288000` — 500 MiB)
- `DOCMORPH_MAX_PDF_PAGES` (default `2000`)
- `DOCMORPH_MAX_OCR_PAGES` (default `500`)
- `DOCMORPH_OUTPUT_TTL_SECONDS` (default `1800` — 30 min)
- `DOCMORPH_JOB_TIMEOUT_SECONDS` (default `600` — 10 min)
- `DOCMORPH_TESSERACT_CMD`, `DOCMORPH_LIBREOFFICE_CMD` (optional binary path overrides)
- `VITE_API_BASE_URL` (default `http://127.0.0.1:8000`)
- `VITE_GITHUB_URL` (default `https://github.com/krish0145/DocMorph`)
