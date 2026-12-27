# Phase 3 Implementation Plan & Universal Document Format Roadmap

_Prepared: 2026-12-27 (Awaiting user approval before implementation or global software installs)_

## 1. Proposed Phase 3 Enhancements (Sections B, C, D)

### B. OCR-Assisted Image Text Editing (Optional Mode)
- **Use case:** Legitimate, authorized edits to embedded images and scanned PDF templates.
- **Dependencies:** Tesseract OCR (`Apache-2.0`) + Pillow (`MIT-CMU`) + optional OpenCV/NumPy (`MIT`/`BSD`) for inpainting/background sampling (evaluate lightweight Pillow-only vs `opencv-python-headless` before adding).
- **Workflow:**
  1. Detect text regions via `pytesseract.image_to_data` returning bounding boxes, text, and per-word confidence.
  2. Display interactive bounding-box overlay with confidence color indicators (warn below 75%).
  3. Require explicit user confirmation for every selected box before applying edits.
  4. Approximate local background color (edge median sampling) and font size/color; render replacement on a **copy** while keeping the original image/PDF untouched.
  5. Show before-and-after previews side by side.
- **Limitations & Warnings:**
  - Complex/gradient/textured backgrounds and low-confidence OCR scans cannot be edited seamlessly.
  - Approximate font matching only (no guarantee of exact original typeface fidelity).
  - Authorized-use reminder displayed inline.

### C. DOCX (and DOC) Live Document Preview
- **Implementation:** Local LibreOffice headless subprocess (`shell=False`, isolated `-env:UserInstallation` temp profile, strict timeout) converting `.docx`/`.doc` to a temporary PDF inside the job/document workspace, then reusing the existing locally bundled PDF.js `LivePreview` component.
- **Guarantees:** Original Word file stays untouched; temp preview PDF is cleaned up automatically on delete/TTL expiration.
- **Limitations:** Rendering may differ slightly from Microsoft Word (font substitution, line-wrap shifts, complex SmartArt/macros). Gracefully disabled with install guidance when LibreOffice is absent.

### D. DOCX (and DOC) Remove Pages
- **Challenge:** Word documents use **dynamic reflow pagination** — unlike PDFs, `.docx` files do not store fixed page boundaries inside OOXML.
- **Recommended Dual Approach:**
  1. **Visual Selection + PDF Export (Reliable):** Render pages via LibreOffice → PDF, show thumbnails in existing `RemovePagesPage`, let user pick pages, and explicitly export a **PDF** (clearly labeled as PDF conversion, never silently renaming or pretending it's DOCX).
  2. **Editable DOCX Page Removal (Research/Limited):** LibreOffice cannot cleanly drop arbitrary dynamic pages back to identical DOCX without section/flow reflow; feasible only where explicit page breaks (`<w:br w:type="page"/>`) or section breaks exist. Mark as **Experimental / Break-based** only if implemented and verified — never claim lossless editable DOCX page removal.

---

## 2. Universal Document Format Architecture (Section F)

### Centralized Format Layer (`backend/app/core/format_manager.py` — planned Phase 3)
Single source of truth shared by all 12 tools:
- Extension + magic-byte + MIME detection (`.pdf`, `.docx`, `.doc` [OLE2 `\xd0\xcf\x11\xe0`], `.txt`, `.md`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`, `.tiff`).
- Declares processing mode per `(tool, input_format, output_format)`:
  - `native` — direct lossless/library handling (no external conversion)
  - `converted` — requires LibreOffice / Tesseract / ReportLab (warns user clearly before running)
  - `unsupported` — disabled honestly in UI and rejected by backend
- Never silently converts file formats; always lets users pick output format when multiple are supported.

### Tool-by-Tool Input & Output Compatibility Matrix

| # | Tool | `.pdf` | `.docx` | `.doc` (Legacy) | Other Inputs | Output Options | Dependency Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **Smart Replace** | **Native** (true redaction) | **Native** (OOXML XML) | **Convert → DOCX** (LO) | Optional image OCR (Phase 3) | Matches input (DOC→DOCX/PDF) | LO for `.doc`; Tesseract for scanned/image OCR |
| 2 | **Extract Text** | **Native** (Modes A/C) | **Native** (text) | **Convert → DOCX/TXT** (LO) | `.txt`, `.md`, images (OCR) | `.txt`, `.md`, `.docx`, `.zip` | Tesseract for Mode B & image OCR; LO for `.doc` |
| 3 | **OCR Scanner** | **Convert/Render** | Extract embedded imgs | **Convert → PDF** (LO) | `.png`, `.jpg`, `.tiff`, `.webp` | `.txt`, `.docx`, searchable `.pdf` | Tesseract (+ language packs) required |
| 4 | **Remove Pages** | **Native** | **LO Preview → PDF** *(editable break-based experimental)* | **LO Preview → PDF** | — | `.pdf` *(explicit conversion)* | LO required for `.docx`/`.doc` |
| 5 | **Merge Documents** | **Native** | **Native/LO → PDF** *(DOCX→DOCX limited)* | **LO → PDF** | Images, `.txt`, `.md` → PDF | `.pdf` (mixed), `.docx` (DOCX-only experimental) | LO required for `.doc`/`.docx`→PDF |
| 6 | **Split Documents** | **Native** | **LO → PDF** *(split pages)* | **LO → PDF** | — | `.pdf` / `.zip` | LO required for `.docx`/`.doc` |
| 7 | **Convert Files** | **Native** → TXT/IMG; `pdf2docx` → DOCX | **LO** → PDF; native → TXT | **LO** → PDF/DOCX/TXT | `.txt`, `.md`, `.png`, `.jpg`, `.webp`, `.tiff` | `.pdf`, `.docx`, `.txt`, `.md`, `.png`, `.jpg`, `.zip` | LO for Office; Tesseract for searchable PDF |
| 8 | **Compress Documents** | **Native** (PyMuPDF + opt. GS) | **Native** (recompress embedded images in ZIP) | **LO → DOCX/PDF** | Images (quality/resize) | Matches input (or `.pdf`) | Ghostscript optional for PDF |
| 9 | **Organize Documents** | **Native** | **LO → PDF** | **LO → PDF** | Images → PDF order | `.pdf` | LO required for `.docx`/`.doc` |
| 10 | **Extract Images** | **Native** (raster + page render) | **Native** (`word/media/*`) | **LO → DOCX** then extract | — | Individual images / `.zip` | LO required for `.doc` |
| 11 | **Add Watermark** | **Native** | **Native** (header VML) or **LO → PDF** | **LO → PDF** | Watermark image: `.png`/`.jpg` | `.pdf` (reliable) / `.docx` | LO for `.doc` & DOCX preview |
| 12 | **Live Preview** | **Native** (PDF.js) | **LO → temp PDF** | **LO → temp PDF** | Images (native `<img>`), `.txt`/`.md` | Read-only preview | LO required for `.docx`/`.doc` |

> **Rule:** Formats requiring **LibreOffice** or **Tesseract** remain dynamically disabled via `/api/v1/capabilities` until installed and verified. No format is advertised as live until tested with synthetic fixtures.

## 3. Recommended Phase 3 Installation Request (Requires Your Approval)
Before implementing Phase 3, please confirm if I may install:
- **Tesseract OCR** (`winget install UB-Mannheim.TesseractOCR` — Apache-2.0; plus optional `hin`/`guj` language packs)
- **LibreOffice** (`winget install TheDocumentFoundation.LibreOffice` — MPL-2.0)
- **Ghostscript** *(keep optional)*

Also confirm whether you want `pdf2docx` installed/tested in `backend/.venv` for `PDF → DOCX` conversion.
