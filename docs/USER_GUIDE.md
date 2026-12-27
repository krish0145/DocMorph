# User Guide — DocMorph

Every tool in DocMorph follows the same privacy-first workflow: **Upload → Configure → Preview/Review → Process → Download**. Original uploaded files are never overwritten.

## Tool-by-Tool Reference & Compatibility Matrix

| # | Tool | Inputs | Outputs | Key Options & Notes |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **Smart Replace** | `.pdf`, `.docx`, `.doc` | `.pdf` / `.docx` *(native)* | Unified 3-tab workspace (**Text Replace**, **Smart Dates**, **Page Numbers**). Single upload, Undo/Redo, Reset, Analyze All, match review/exclusion, conflict warnings, single export. Legacy `.doc` converts to native editable `.docx` via LibreOffice. Zero matches copy the original file byte-for-byte. |
| 2 | **Extract Text** | `.pdf`, `.docx`, `.doc`, `.txt`, `.md` | `.txt`, `.md`, `.docx`, `.zip` | **Mode A:** Text only. **Mode B:** Text + OCR on scanned pages (needs Tesseract). **Mode C:** Text + embedded images ZIP with JSON manifest. Includes editable text preview, search, copy, word/char counts. |
| 3 | **OCR Scanner** | `.pdf`, `.docx`, `.doc`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`, `.tiff` | `.txt`, `.docx`, searchable `.pdf` | Supports installed Tesseract languages (`eng`, `hin`, `guj`, etc.). Optional grayscale, denoise, contrast, threshold, and deskew preprocessing. DOCX renders via LibreOffice without duplicating existing searchable text. |
| 4 | **Remove Pages** | `.pdf`, `.docx`, `.doc` | `.pdf` | Visual thumbnail grid (paginated), range input (`1, 3-5, 8`), select all/odd/even/invert, blank-page detection, zero-page guard. Word files convert explicitly to PDF. |
| 5 | **Merge Documents** | `.pdf`, `.docx`, `.doc`, `.txt`, `.md`, images | `.pdf` | Up to 50 files / 1 GiB combined target limit. Reorder via drag-and-drop or accessible move-up/down buttons. Optional bookmark preservation. |
| 6 | **Split Documents** | `.pdf`, `.docx`, `.doc` | `.pdf` / `.zip` | 6 modes: selected pages, custom ranges, every page, every N pages, odd pages, even pages. Individual PDF for 1 output or ZIP for multiple. |
| 7 | **Convert Files** | `.pdf`, `.docx`, `.doc`, `.txt`, `.md`, images | `.pdf`, `.docx`, `.txt`, `.md`, `.png`, `.jpg`, `.webp`, `.zip` | `PDF → DOCX` uses `pdf2docx` (best-effort). `PDF → PNG/JPG` supports 72/150/300/custom DPI. Images→PDF supports page size, orientation, margins, quality, aspect fit. Hindi/Gujarati `TXT/MD → PDF` uses LibreOffice/HarfBuzz. |
| 8 | **Compress Documents** | `.pdf`, `.docx`, `.doc`, `.png`, `.jpg`, `.jpeg`, `.webp` | Matches input *(or `.pdf`/`.docx`)* | Low / Balanced / High / Custom presets without Ghostscript. If output isn't smaller, DocMorph returns the original file untouched (`no_savings: true`). |
| 9 | **Organize Documents** | `.pdf`, `.docx`, `.doc` | `.pdf` | Reorder, rotate (`90°/180°/270°`), duplicate, reverse order, insert blank pages, with undo/redo before export. |
| 10 | **Extract Images** | `.pdf`, `.docx`, `.doc` | `.png`, `.jpg`, `.zip` | Extracts embedded raster images in original quality, filters small icons, deduplicates via SHA-256, and includes a JSON manifest in ZIP exports. |
| 11 | **Add Watermark** | `.pdf`, `.docx`, `.doc` (+ `.png`/`.jpg` mark) | `.pdf` | Text (centered or tiled) or image watermark, font size, color, opacity, rotation, position, target all/odd/even/range pages. |
| 12 | **Live Document Preview** | `.pdf`, `.docx`, `.doc`, `.txt`, `.md`, images | Read-only preview | Local PDF.js rendering with zoom, fit width/page, thumbnails, text search, fullscreen, keyboard nav, and original-vs-processed comparison. |

## Smart Replace Tips
- **Text Replace:** Use **Whole word** when replacing short numbers or roll numbers so substrings inside longer codes aren't altered.
- **Smart Dates:** Both Existing Date and Replacement Date accept `DD/MM/YYYY` with automatic `/` insertion, leap-year validation (`29/02/2024` valid, `29/02/2025` rejected), and an optional calendar picker. Ambiguous dates (like `05/08/2026`) require explicit confirmation before applying.
- **Page Numbers:** On PDFs, existing margin numbers are safely redacted before inserting new ones. On Word `.docx`/`.doc`, DocMorph writes native automatic `PAGE` / `NUMPAGES` XML fields.
- **Word Layout Differences:** Live Preview renders `.docx`/`.doc` through LibreOffice, which may differ slightly in tab stops or line breaks from Microsoft Word. Exported `.docx` preserves original header alignment XML (`<w:jc>`).
- **Deferred Feature:** Direct OCR editing of text inside embedded/standalone raster images is deferred to a future release.

## Known Limitations
- Password-protected PDFs are detected and rejected cleanly (no password cracking).
- OCR accuracy drops on handwriting, complex equations, diagrams, or very blurry scans.
- In-memory upload, document, and job states reset if you restart the backend.
- Completed output downloads expire after `30 minutes` by default (`DOCMORPH_OUTPUT_TTL_SECONDS`).
