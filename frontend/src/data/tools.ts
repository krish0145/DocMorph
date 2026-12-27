export type ToolCategoryId = 'transformation' | 'extraction' | 'organization' | 'conversion';

export interface ToolDefinition {
  id: string;
  name: string;
  shortDescription: string;
  detailedDescription: string;
  category: ToolCategoryId;
  formats: string[];
  phase: 2 | 3;
  iconName:
    | 'Replace'
    | 'FileText'
    | 'ScanText'
    | 'FileMinus2'
    | 'Merge'
    | 'Scissors'
    | 'ArrowLeftRight'
    | 'Minimize2'
    | 'LayoutGrid'
    | 'Images'
    | 'Stamp'
    | 'Eye';
  highlights: string[];
  optionalDeps?: Array<'tesseract' | 'libreoffice' | 'ghostscript'>;
}

export const TOOL_CATEGORIES: Array<{ id: ToolCategoryId | 'all'; label: string }> = [
  { id: 'all', label: 'All Tools' },
  { id: 'transformation', label: 'Document Transformation' },
  { id: 'extraction', label: 'Text & Image Extraction' },
  { id: 'organization', label: 'PDF Organization' },
  { id: 'conversion', label: 'File Conversion & Optimization' },
];

export const TOOLS: ToolDefinition[] = [
  {
    id: 'smart-replace',
    name: 'Smart Replace',
    shortDescription:
      'Find and genuinely replace names, roll numbers, and custom text across PDF or DOCX files with review before export.',
    detailedDescription:
      'Flagship document-wide text replacement engine using true PDF content removal (not white rectangles) and run-preserving DOCX updates, with multi-rule conflict protection, overflow checks, and match exclusion.',
    category: 'transformation',
    formats: ['PDF', 'DOCX', 'DOC'],
    phase: 2,
    iconName: 'Replace',
    highlights: [
      'Dynamic multi-rule replacement without cascading edits',
      'Case-sensitive and whole-word matching',
      'Review, exclude individual matches, and inspect overflow warnings',
      'Scanned PDF detection with optional OCR inspection',
    ],
    optionalDeps: ['tesseract'],
  },
  {
    id: 'add-watermark',
    name: 'Add Watermark',
    shortDescription:
      'Apply customizable text or image watermarks with live preview, opacity, rotation, and tiled placement.',
    detailedDescription:
      'Stamp branding, draft labels, or logo watermarks across all, selected, odd, or even PDF pages while preserving existing document content.',
    category: 'transformation',
    formats: ['PDF', 'PNG', 'JPG'],
    phase: 3,
    iconName: 'Stamp',
    highlights: [
      'Custom text size, color, opacity, rotation, and tiling',
      'PNG/JPG image watermarks with aspect-ratio preservation',
      'Target all, selected, odd, or even pages',
    ],
  },
  {
    id: 'live-preview',
    name: 'Live Document Preview',
    shortDescription:
      'Inspect PDFs locally with lazy rendering, thumbnails, zoom, text search, and side-by-side output comparison.',
    detailedDescription:
      'Reusable PDF.js document viewer designed for large documents with virtualized thumbnails, render cancellation, keyboard navigation, and original-vs-processed comparison. No direct PDF editing.',
    category: 'transformation',
    formats: ['PDF', 'DOCX', 'DOC'],
    phase: 2,
    iconName: 'Eye',
    highlights: [
      'Zoom, fit-to-width, fit-to-page, and fullscreen mode',
      'Lazy page rendering and virtualized thumbnail sidebar',
      'Original vs processed document comparison',
    ],
  },
  {
    id: 'extract-text',
    name: 'Extract Text',
    shortDescription:
      'Pull clean text in Text-Only, Text + OCR, or Text + Images mode and export to TXT, Markdown, or DOCX.',
    detailedDescription:
      'Flexible text extraction preserving Unicode, reading order, and paragraphs, with optional OCR for scanned pages and ZIP bundling for embedded images with a manifest.',
    category: 'extraction',
    formats: ['PDF', 'DOCX', 'DOC', 'TXT', 'MD'],
    phase: 2,
    iconName: 'FileText',
    highlights: [
      'Three modes: Text Only, Text + OCR, and Text + Images (ZIP)',
      'Search, edit in plain text area, copy, and check word/char counts',
      'Download as TXT, Markdown, or DOCX',
    ],
    optionalDeps: ['tesseract'],
  },
  {
    id: 'ocr-scanner',
    name: 'OCR Scanner',
    shortDescription:
      'Recognize text in scanned PDFs, screenshots, and images using local Tesseract OCR and export searchable PDFs.',
    detailedDescription:
      'Local Optical Character Recognition powered by Tesseract with dynamic language-pack detection, optional image preprocessing (grayscale, denoise, contrast, threshold, deskew), and invisible-text-layer searchable PDF output.',
    category: 'extraction',
    formats: ['PDF', 'PNG', 'JPG', 'TIFF', 'WEBP'],
    phase: 3,
    iconName: 'ScanText',
    highlights: [
      'Multi-page scanned PDFs and batch image uploads',
      'Dynamic detection of installed Tesseract language packs',
      'Optional preprocessing and editable text preview before download',
    ],
    optionalDeps: ['tesseract'],
  },
  {
    id: 'extract-images',
    name: 'Extract Images',
    shortDescription:
      'Detect and extract embedded raster images in original quality with hash-based deduplication and ZIP export.',
    detailedDescription:
      'Inspect every embedded raster image with source page number, dimensions, and format. Filter small icons, deduplicate repeated logos via SHA-256, and optionally render pages for vector diagrams.',
    category: 'extraction',
    formats: ['PDF', 'PNG', 'JPG', 'ZIP'],
    phase: 3,
    iconName: 'Images',
    highlights: [
      'Original format & quality preservation where possible',
      'SHA-256 duplicate detection and minimum size filter',
      'Individual downloads or selected batch ZIP',
    ],
  },
  {
    id: 'remove-pages',
    name: 'Remove Pages',
    shortDescription:
      'Delete unwanted pages visually with lazy thumbnails, range expressions, blank-page detection, and safe guards.',
    detailedDescription:
      'Select pages individually, by odd/even/invert controls, or using range expressions like 2-5,8,10-12. Prevents zero-page exports and verifies every page number.',
    category: 'organization',
    formats: ['PDF', 'DOCX', 'DOC'],
    phase: 2,
    iconName: 'FileMinus2',
    highlights: [
      'Range syntax support (e.g., 1, 1-5, 2-5,8,10-12)',
      'Odd, even, invert, select-all, and blank-page heuristics',
      'Prevents accidentally exporting an empty PDF',
    ],
  },
  {
    id: 'merge-pdf',
    name: 'Merge Documents',
    shortDescription:
      'Combine up to 50 PDF, Word, text, or image files in any order with accessible reordering and bookmarks.',
    detailedDescription:
      'Drag-and-drop or keyboard-reorder PDFs, DOCX, DOC, TXT, MD, and images into a single PDF while preserving original page dimensions and orientations.',
    category: 'organization',
    formats: ['PDF', 'DOCX', 'DOC', 'IMG'],
    phase: 2,
    iconName: 'Merge',
    highlights: [
      'Up to 50 PDF files / 1 GB combined target limit',
      'Accessible move-up/move-down reordering',
      'Optional bookmark preservation and custom output filename',
    ],
  },
  {
    id: 'split-pdf',
    name: 'Split Documents',
    shortDescription:
      'Split PDF or Word documents by custom ranges, every page, every N pages, odd/even, or selected pages.',
    detailedDescription:
      'Six flexible splitting modes with thumbnail previews, strict range validation, individual file downloads, and combined ZIP export (Word files converted explicitly via LibreOffice).',
    category: 'organization',
    formats: ['PDF', 'DOCX', 'DOC', 'ZIP'],
    phase: 2,
    iconName: 'Scissors',
    highlights: [
      'Custom ranges, every page, every N pages, odd/even modes',
      'Individual file downloads or single combined ZIP',
      'Range validation and output previews',
    ],
  },
  {
    id: 'organize-pdf',
    name: 'Organize PDF',
    shortDescription:
      'Reorder, rotate, duplicate, reverse, and insert blank pages with virtualized thumbnails and undo/redo.',
    detailedDescription:
      'Visual page workspace engineered for large PDFs using virtualized thumbnails, multi-select batch rotation (90°/180°/270°), duplication, reversal, blank page insertion, and full undo/redo history.',
    category: 'organization',
    formats: ['PDF'],
    phase: 3,
    iconName: 'LayoutGrid',
    highlights: [
      'Drag-and-drop plus accessible move-up/move-down controls',
      'Batch rotate, duplicate, reverse, and insert blank pages',
      'Undo/redo history and reset before export',
    ],
  },
  {
    id: 'convert-files',
    name: 'Convert Files',
    shortDescription:
      'Convert between PDF, DOCX, TXT, JPG, PNG, and searchable PDFs with DPI, margin, and layout controls.',
    detailedDescription:
      'Unified local conversion center supporting PDF-to-TXT/DOCX/JPG/PNG, Image(s)-to-PDF, TXT-to-PDF, DOCX-to-PDF (requires LibreOffice), and Scanned-to-Searchable PDF (requires Tesseract).',
    category: 'conversion',
    formats: ['PDF', 'DOCX', 'DOC', 'TXT', 'MD', 'IMG'],
    phase: 3,
    iconName: 'ArrowLeftRight',
    highlights: [
      'PDF-to-image at 72, 150, 300, or safe custom DPI',
      'Image-to-PDF page sizes, orientation, margins, and aspect fit',
      'Clear dependency checks disabling unavailable conversions honestly',
    ],
    optionalDeps: ['libreoffice', 'tesseract'],
  },
  {
    id: 'compress-pdf',
    name: 'Compress PDF',
    shortDescription:
      'Reduce PDF file size using honest Low, Balanced, High, or Custom presets while keeping text and vectors sharp.',
    detailedDescription:
      'Optimizes PDF object tables and recompresses embedded raster images safely. Displays real before/after byte sizes and offers your original file if compression produces a larger result.',
    category: 'conversion',
    formats: ['PDF'],
    phase: 3,
    iconName: 'Minimize2',
    highlights: [
      'Low, Balanced, High, and Custom compression presets',
      'Optional metadata removal and image DPI/quality controls',
      'Real percentage saved — never fabricated savings',
    ],
    optionalDeps: ['ghostscript'],
  },
];
