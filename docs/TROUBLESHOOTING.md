# Troubleshooting — DocMorph

## Backend / Frontend Won't Start
- **Port already in use (`8000` or `5173`):** Check running terminals/processes and close the previous DocMorph instance. `start.bat` / `start.sh` check port availability before launching.
- **Backend shows "Unavailable" in the UI:** Ensure FastAPI is running on `http://127.0.0.1:8000` and Vite proxy is active on `http://127.0.0.1:5173`. Check `VITE_API_BASE_URL` if customized.
- **`Host` header error (`400 Invalid host header`):** Access DocMorph via `http://127.0.0.1:5173` or `http://localhost:5173`. If hosting on a custom hostname, add it to `DOCMORPH_ALLOWED_HOSTS`.

## Missing Optional Dependencies
- **OCR Scanner / Mode B disabled:** Install Tesseract OCR (`winget install UB-Mannheim.TesseractOCR` on Windows) and restart the backend so `/api/v1/capabilities` refreshes.
- **Hindi (`hin`) or Gujarati (`guj`) missing in OCR:** Verify `hin.traineddata` and `guj.traineddata` exist in Tesseract's `tessdata` folder or `%LOCALAPPDATA%\DocMorph\tessdata`.
- **Searchable PDF OCR fails on Windows:** Ensure `pdf.ttf`, `configs/`, and `tessconfigs/` are copied alongside `.traineddata` files in `%LOCALAPPDATA%\DocMorph\tessdata`.
- **Word preview / `.doc` conversion disabled:** Install LibreOffice (`winget install TheDocumentFoundation.LibreOffice` on Windows) and restart the backend.

## Document Processing Errors
- **`UNSUPPORTED_FILE_TYPE` / `MACROS_BLOCKED`:** Macro-enabled Office files (`.docm`, `.dotm`, `.xlsm`) and scripts (`.svg`, `.html`, `.js`, `.exe`) are intentionally blocked. Re-save trusted documents as standard `.docx` or `.pdf`.
- **`ZIP_BOMB_BLOCKED` / `UNSAFE_ARCHIVE`:** Rejected for exceeding safe expansion ratios (`>100×`), entry count (`>5,000`), uncompressed size (`>512 MiB`), or containing path-traversal archive entries.
- **`CORRUPTED_PDF` / `PASSWORD_REQUIRED`:** Encrypted PDFs must be unlocked by the document owner before uploading. DocMorph never attempts password cracking.
- **`PROCESSING_TIMEOUT`:** Try splitting or targeting a smaller page range, or raise `DOCMORPH_JOB_TIMEOUT_SECONDS` in `backend/.env`.
- **Compression says "No savings":** Already-optimized or vector-heavy PDFs cannot always shrink further without Ghostscript; DocMorph honestly returns the original file untouched.
- **Word header/layout looks slightly shifted in Live Preview:** LibreOffice font metrics differ slightly from Microsoft Word. Download the `.docx` and inspect in Word to confirm original alignment XML is preserved.
- **`404` on download or preview after restart:** In-memory document and job records reset on backend restart; re-upload the document.
