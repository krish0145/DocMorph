"""Phase 2 core document-processing API endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.core.session import get_session_id
from app.services.file_converter import OrientationPreset, PageSizePreset, convert_files_task
from app.services.image_extractor import extract_images_task
from app.services.image_text_editor import (
    apply_image_text_edits_task,
    detect_image_text_regions,
)
from app.services.ocr_service import OcrExportFormat, ocr_scan_task
from app.services.page_numbering import (
    PageNumAlign,
    PageNumFormat,
    PageNumMode,
    PageNumPosition,
    modify_page_numbers_task,
)
from app.services.page_remover import remove_pages_task
from app.services.pdf_compressor import CompressionPreset, compress_document_task
from app.services.pdf_merger import merge_pdfs_task
from app.services.pdf_organizer import organize_document_task
from app.services.pdf_splitter import SplitMode, split_pdf_task
from app.services.smart_date_replace import apply_date_replace_task, detect_dates_in_document
from app.services.smart_replace import (
    ReplaceRule,
    analyze_document_matches,
    smart_replace_task,
)
from app.services.smart_replace_workspace import (
    analyze_unified_workspace,
    apply_unified_workspace_task,
    detect_ocr_for_document_image,
    discover_document_images,
    read_discovered_image_bytes,
)
from app.services.text_extractor import ExportFormat, ExtractMode, extract_text_task
from app.services.watermark_service import (
    PageTarget,
    WatermarkPosition,
    add_watermark_task,
)
from app.utils.dependencies import detect_dependencies

router = APIRouter(tags=["Core Tools"])


class RuleInput(BaseModel):
    rule_id: str = Field(default="r1", max_length=64)
    find_text: str = Field(min_length=1, max_length=500)
    replace_text: str = Field(default="", max_length=500)
    case_sensitive: bool = False
    whole_word: bool = False


class SmartReplaceAnalyzeRequest(BaseModel):
    document_id: str = Field(min_length=1)
    rules: list[RuleInput] = Field(min_length=1, max_length=50)
    page_range: str | None = None


class SmartReplaceApplyRequest(BaseModel):
    document_id: str = Field(min_length=1)
    rules: list[RuleInput] = Field(min_length=1, max_length=50)
    page_range: str | None = None
    excluded_match_ids: list[str] = Field(default_factory=list)
    output_filename: str | None = Field(default=None, max_length=150)


class ExtractTextRequest(BaseModel):
    document_id: str = Field(min_length=1)
    mode: ExtractMode = "text_only"
    export_format: ExportFormat = "txt"
    page_range: str | None = None
    include_page_separators: bool = True
    output_filename: str | None = Field(default=None, max_length=150)


class RemovePagesRequest(BaseModel):
    document_id: str = Field(min_length=1)
    pages_to_remove: list[int] = Field(default_factory=list)
    page_range: str | None = None
    output_filename: str | None = Field(default=None, max_length=150)


class MergeRequest(BaseModel):
    document_ids: list[str] = Field(min_length=2, max_length=50)
    preserve_bookmarks: bool = True
    output_filename: str | None = Field(default=None, max_length=150)


class SplitRequest(BaseModel):
    document_id: str = Field(min_length=1)
    mode: SplitMode = "selected"
    page_range: str | None = None
    every_n: int = Field(default=1, ge=1, le=2000)
    output_filename: str | None = Field(default=None, max_length=150)


def _to_rules(inputs: list[RuleInput]) -> list[ReplaceRule]:
    return [
        ReplaceRule(
            rule_id=item.rule_id or f"r{idx}",
            find_text=item.find_text,
            replace_text=item.replace_text,
            case_sensitive=item.case_sensitive,
            whole_word=item.whole_word,
        )
        for idx, item in enumerate(inputs, start=1)
    ]


class ConvertRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=50)
    target_format: str = Field(min_length=2, max_length=10)
    page_range: str | None = None
    dpi: int = Field(default=150, ge=72, le=400)
    page_size: PageSizePreset = "a4"
    orientation: OrientationPreset = "portrait"
    margin_mm: float = Field(default=10.0, ge=0.0, le=40.0)
    fit_to_page: bool = True
    quality: int = Field(default=85, ge=30, le=100)
    background_color: str = "#FFFFFF"
    output_filename: str | None = Field(default=None, max_length=150)


@router.post("/smart-replace/analyze", summary="Detect Smart Replace matches before export")
async def smart_replace_analyze(payload: SmartReplaceAnalyzeRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    rules = _to_rules(payload.rules)
    return analyze_document_matches(
        doc, rules, payload.page_range, settings=request.app.state.settings
    )


@router.post("/smart-replace", summary="Apply Smart Replace in background job")
async def smart_replace_apply(payload: SmartReplaceApplyRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    rules = _to_rules(payload.rules)
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="smart-replace",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=doc.page_count or 1,
    )
    job_manager.submit_job(
        job,
        lambda rec: smart_replace_task(
            rec,
            doc,
            rules=rules,
            page_range=payload.page_range,
            excluded_match_ids=payload.excluded_match_ids,
            output_filename=payload.output_filename,
            settings=request.app.state.settings,
        ),
    )
    return job.to_public_dict()


@router.post("/extract-text", summary="Extract text (and optional images) in background job")
async def extract_text(payload: ExtractTextRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    deps = detect_dependencies(request.app.state.settings)
    has_tesseract = bool(deps["external"]["tesseract"]["available"])
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="extract-text",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=doc.page_count or 1,
    )
    job_manager.submit_job(
        job,
        lambda rec: extract_text_task(
            rec,
            doc,
            mode=payload.mode,
            export_format=payload.export_format,
            page_range=payload.page_range,
            include_page_separators=payload.include_page_separators,
            tesseract_available=has_tesseract,
            settings=request.app.state.settings,
            output_filename=payload.output_filename,
        ),
    )
    return job.to_public_dict()


@router.post("/remove-pages", summary="Remove selected pages from a PDF in background job")
async def remove_pages(payload: RemovePagesRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="remove-pages",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=doc.page_count,
    )
    job_manager.submit_job(
        job,
        lambda rec: remove_pages_task(
            rec,
            doc,
            settings=request.app.state.settings,
            pages_to_remove=payload.pages_to_remove,
            page_range=payload.page_range,
            output_filename=payload.output_filename,
        ),
    )
    return job.to_public_dict()


@router.post("/merge", summary="Merge multiple PDF files in order")
async def merge_pdfs(payload: MergeRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc_store = request.app.state.document_store
    settings = request.app.state.settings
    docs = [doc_store.get(did, session_id) for did in payload.document_ids]
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=docs[0].session_owner,
        operation="merge-pdf",
        source_filename=f"{len(docs)} PDF files",
        source_size_bytes=sum(d.size_bytes for d in docs),
        total_pages=sum(d.page_count for d in docs),
    )
    job_manager.submit_job(
        job,
        lambda rec: merge_pdfs_task(
            rec,
            docs,
            settings=settings,
            preserve_bookmarks=payload.preserve_bookmarks,
            output_filename=payload.output_filename,
            max_files=settings.max_merge_files,
            max_combined_bytes=settings.max_combined_upload_bytes,
        ),
    )
    return job.to_public_dict()


@router.post("/split", summary="Split a PDF using selected mode")
async def split_pdf(payload: SplitRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="split-pdf",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=doc.page_count,
    )
    job_manager.submit_job(
        job,
        lambda rec: split_pdf_task(
            rec,
            doc,
            settings=request.app.state.settings,
            mode=payload.mode,
            page_range=payload.page_range,
            every_n=payload.every_n,
            output_filename=payload.output_filename,
        ),
    )
    return job.to_public_dict()


@router.post("/convert", summary="Universal document and image format conversion")
async def convert_files(payload: ConvertRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc_store = request.app.state.document_store
    settings = request.app.state.settings
    docs = [doc_store.get(did, session_id) for did in payload.document_ids]
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=docs[0].session_owner,
        operation="convert-files",
        source_filename=(docs[0].filename if len(docs) == 1 else f"{len(docs)} files"),
        source_size_bytes=sum(d.size_bytes for d in docs),
        total_pages=len(docs),
    )
    job_manager.submit_job(
        job,
        lambda rec: convert_files_task(
            rec,
            docs,
            settings,
            target_format=payload.target_format,
            page_range=payload.page_range,
            dpi=payload.dpi,
            page_size=payload.page_size,
            orientation=payload.orientation,
            margin_mm=payload.margin_mm,
            fit_to_page=payload.fit_to_page,
            quality=payload.quality,
            background_color=payload.background_color,
            output_filename=payload.output_filename,
        ),
    )
    return job.to_public_dict()


class OcrRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=50)
    language: str = Field(default="eng", max_length=40)
    export_format: OcrExportFormat = "txt"
    page_range: str | None = None
    grayscale: bool = False
    denoise: bool = False
    contrast: bool = False
    threshold: bool = False
    deskew: bool = False
    output_filename: str | None = Field(default=None, max_length=150)


class CompressRequest(BaseModel):
    document_id: str = Field(min_length=1)
    preset: CompressionPreset = "balanced"
    image_dpi: int = Field(default=150, ge=40, le=400)
    image_quality: int = Field(default=72, ge=25, le=95)
    strip_metadata: bool = False
    output_filename: str | None = Field(default=None, max_length=150)


class OrganizePageItem(BaseModel):
    source_page: int | None = Field(default=None, ge=1)
    rotation: int = Field(default=0)


class OrganizeRequest(BaseModel):
    document_id: str = Field(min_length=1)
    pages: list[OrganizePageItem] = Field(min_length=1, max_length=2000)
    output_filename: str | None = Field(default=None, max_length=150)


class ExtractImagesRequest(BaseModel):
    document_id: str = Field(min_length=1)
    page_range: str | None = None
    min_dimension: int = Field(default=32, ge=0, le=5000)
    deduplicate: bool = True
    output_filename: str | None = Field(default=None, max_length=150)


class WatermarkRequest(BaseModel):
    document_id: str = Field(min_length=1)
    kind: Literal["text", "image"] = "text"
    text: str = Field(default="CONFIDENTIAL", max_length=160)
    font_size: float = Field(default=42.0, ge=8.0, le=160.0)
    color_hex: str = Field(default="#6366F1", max_length=12)
    opacity: float = Field(default=0.25, ge=0.05, le=1.0)
    rotation: float = Field(default=35.0, ge=-90.0, le=90.0)
    position: WatermarkPosition = "center"
    watermark_document_id: str | None = None
    image_scale_pct: float = Field(default=35.0, ge=5.0, le=95.0)
    page_target: PageTarget = "all"
    page_range: str | None = None
    output_filename: str | None = Field(default=None, max_length=150)


@router.post("/ocr", summary="Local Tesseract OCR scanner (TXT, DOCX, Searchable PDF)")
async def run_ocr(payload: OcrRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc_store = request.app.state.document_store
    settings = request.app.state.settings
    docs = [doc_store.get(did, session_id) for did in payload.document_ids]
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=docs[0].session_owner,
        operation="ocr-scanner",
        source_filename=(docs[0].filename if len(docs) == 1 else f"{len(docs)} files"),
        source_size_bytes=sum(d.size_bytes for d in docs),
        total_pages=len(docs),
    )
    job_manager.submit_job(
        job,
        lambda rec: ocr_scan_task(
            rec,
            docs,
            settings,
            language=payload.language,
            export_format=payload.export_format,
            page_range=payload.page_range,
            grayscale=payload.grayscale,
            denoise=payload.denoise,
            contrast=payload.contrast,
            threshold=payload.threshold,
            deskew=payload.deskew,
            output_filename=payload.output_filename,
        ),
    )
    return job.to_public_dict()


@router.post("/compress", summary="Compress PDF, DOCX, DOC, or image without Ghostscript")
async def compress_document(payload: CompressRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    settings = request.app.state.settings
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="compress-pdf",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=doc.page_count or 1,
    )
    job_manager.submit_job(
        job,
        lambda rec: compress_document_task(
            rec,
            doc,
            settings,
            preset=payload.preset,
            image_dpi=payload.image_dpi,
            image_quality=payload.image_quality,
            strip_metadata=payload.strip_metadata,
            output_filename=payload.output_filename,
        ),
    )
    return job.to_public_dict()


@router.post("/organize", summary="Reorder, rotate, duplicate, or add blank pages")
async def organize_document(payload: OrganizeRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    settings = request.app.state.settings
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="organize-pdf",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=len(payload.pages),
    )
    pages_payload = [p.model_dump() for p in payload.pages]
    job_manager.submit_job(
        job,
        lambda rec: organize_document_task(
            rec,
            doc,
            settings,
            pages=pages_payload,
            output_filename=payload.output_filename,
        ),
    )
    return job.to_public_dict()


@router.post("/extract-images", summary="Extract embedded raster images from PDF/DOCX/DOC")
async def extract_images(payload: ExtractImagesRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    settings = request.app.state.settings
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="extract-images",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=doc.page_count or 1,
    )
    job_manager.submit_job(
        job,
        lambda rec: extract_images_task(
            rec,
            doc,
            settings,
            page_range=payload.page_range,
            min_dimension=payload.min_dimension,
            deduplicate=payload.deduplicate,
            output_filename=payload.output_filename,
        ),
    )
    return job.to_public_dict()


@router.post("/watermark", summary="Add text or image watermark to PDF/DOCX/DOC")
async def add_watermark(payload: WatermarkRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc_store = request.app.state.document_store
    doc = doc_store.get(payload.document_id, session_id)
    wm_img = (
        doc_store.get(payload.watermark_document_id, session_id)
        if payload.watermark_document_id
        else None
    )
    settings = request.app.state.settings
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="add-watermark",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=doc.page_count or 1,
    )
    job_manager.submit_job(
        job,
        lambda rec: add_watermark_task(
            rec,
            doc,
            settings,
            kind=payload.kind,
            text=payload.text,
            font_size=payload.font_size,
            color_hex=payload.color_hex,
            opacity=payload.opacity,
            rotation=payload.rotation,
            position=payload.position,
            watermark_image=wm_img,
            image_scale_pct=payload.image_scale_pct,
            page_target=payload.page_target,
            page_range=payload.page_range,
            output_filename=payload.output_filename,
        ),
    )
    return job.to_public_dict()


class DateAnalyzeRequest(BaseModel):
    document_id: str = Field(min_length=1)
    page_range: str | None = None


class DateReplacementItem(BaseModel):
    old_date: str = Field(min_length=1, max_length=60)
    new_date: str = Field(default="", max_length=30)
    replacement_text: str = Field(default="", max_length=60)


class DateApplyRequest(BaseModel):
    document_id: str = Field(min_length=1)
    replacements: list[DateReplacementItem] = Field(min_length=1, max_length=50)
    page_range: str | None = None
    output_filename: str | None = Field(default=None, max_length=150)


class PageNumbersRequest(BaseModel):
    document_id: str = Field(min_length=1)
    mode: PageNumMode = "add"
    fmt: PageNumFormat = "numeric"
    start_number: int = Field(default=1, ge=1, le=99999)
    position: PageNumPosition = "footer"
    alignment: PageNumAlign = "center"
    font_name: str = Field(default="helv", max_length=16)
    font_size: float = Field(default=10.0, ge=7.0, le=28.0)
    color_hex: str = Field(default="#334155", max_length=12)
    page_range: str | None = None
    skip_first_page: bool = False
    output_filename: str | None = Field(default=None, max_length=150)


class ImageOcrDetectRequest(BaseModel):
    document_id: str = Field(min_length=1)
    language: str = Field(default="eng", max_length=40)


class ImageOcrEditItem(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(gt=0)
    h: int = Field(gt=0)
    replacement_text: str = Field(default="", max_length=200)


class ImageOcrEditRequest(BaseModel):
    document_id: str = Field(min_length=1)
    edits: list[ImageOcrEditItem] = Field(min_length=1, max_length=200)
    acknowledged_authorized_use: bool = False
    output_filename: str | None = Field(default=None, max_length=150)


@router.post("/smart-replace/dates/analyze", summary="Detect common & ambiguous dates")
async def analyze_dates(payload: DateAnalyzeRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    return detect_dates_in_document(
        doc, page_range=payload.page_range, settings=request.app.state.settings
    )


@router.post("/smart-replace/dates/apply", summary="Replace dates preserving original formats")
async def apply_dates(payload: DateApplyRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="smart-date-replace",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=doc.page_count or 1,
    )
    items = [r.model_dump() for r in payload.replacements]
    job_manager.submit_job(
        job,
        lambda rec: apply_date_replace_task(
            rec,
            doc,
            replacements=items,
            page_range=payload.page_range,
            output_filename=payload.output_filename,
            settings=request.app.state.settings,
        ),
    )
    return job.to_public_dict()


@router.post("/smart-replace/page-numbers", summary="Add, remove, replace or restart page numbers")
async def modify_page_numbers(payload: PageNumbersRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="smart-page-numbers",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=doc.page_count or 1,
    )
    job_manager.submit_job(
        job,
        lambda rec: modify_page_numbers_task(
            rec,
            doc,
            mode=payload.mode,
            fmt=payload.fmt,
            start_number=payload.start_number,
            position=payload.position,
            alignment=payload.alignment,
            font_name=payload.font_name,
            font_size=payload.font_size,
            color_hex=payload.color_hex,
            page_range=payload.page_range,
            skip_first_page=payload.skip_first_page,
            output_filename=payload.output_filename,
            settings=request.app.state.settings,
        ),
    )
    return job.to_public_dict()


@router.post("/smart-replace/image-ocr/detect", summary="Detect OCR text regions in an image")
async def image_ocr_detect(payload: ImageOcrDetectRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    return detect_image_text_regions(doc, request.app.state.settings, language=payload.language)


@router.post(
    "/smart-replace/image-ocr/edit",
    summary="Apply authorized OCR-assisted edits to approved image regions",
)
async def image_ocr_edit(payload: ImageOcrEditRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="image-ocr-edit",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=len(payload.edits),
    )
    edits_list = [e.model_dump() for e in payload.edits]
    job_manager.submit_job(
        job,
        lambda rec: apply_image_text_edits_task(
            rec,
            doc,
            edits=edits_list,
            acknowledged_authorized_use=payload.acknowledged_authorized_use,
            output_filename=payload.output_filename,
        ),
    )
    return job.to_public_dict()


class WorkspaceAnalyzeRequest(BaseModel):
    document_id: str = Field(min_length=1)
    text_rules: list[dict] = Field(default_factory=list)
    date_rules: list[dict] = Field(default_factory=list)
    page_numbers: dict | None = None
    image_edits: list[dict] = Field(default_factory=list)
    page_range: str | None = None


class WorkspaceApplyRequest(WorkspaceAnalyzeRequest):
    excluded_match_ids: list[str] = Field(default_factory=list)
    acknowledged_authorized_use: bool = False
    output_filename: str | None = Field(default=None, max_length=150)


class WorkspaceImageOcrDetectRequest(BaseModel):
    document_id: str = Field(min_length=1)
    image_key: str = Field(min_length=1)
    language: str = Field(default="eng", max_length=40)


@router.get(
    "/smart-replace/workspace/{document_id}/images",
    summary="Discover eligible embedded images inside PDF, DOCX, DOC, or image",
)
async def workspace_discover_images(document_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(document_id, session_id)
    return discover_document_images(doc, request.app.state.settings)


@router.get(
    "/smart-replace/workspace/{document_id}/images/{image_key}",
    summary="Stream raw bytes of a discovered document image for preview",
)
async def workspace_stream_image(document_id: str, image_key: str, request: Request):
    from fastapi.responses import Response

    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(document_id, session_id)
    raw, media_type = read_discovered_image_bytes(doc, image_key, request.app.state.settings)
    return Response(content=raw, media_type=media_type)


@router.post(
    "/smart-replace/workspace/image-ocr/detect",
    summary="Run OCR + sensitivity check on a discovered document image",
)
async def workspace_detect_image_ocr(
    payload: WorkspaceImageOcrDetectRequest, request: Request
) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    return detect_ocr_for_document_image(
        doc,
        payload.image_key,
        request.app.state.settings,
        language=payload.language,
    )


@router.post(
    "/smart-replace/workspace/analyze",
    summary="Analyze all pending unified Smart Replace operations and conflicts",
)
async def workspace_analyze(payload: WorkspaceAnalyzeRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    return analyze_unified_workspace(
        doc,
        request.app.state.settings,
        text_rules=payload.text_rules,
        date_rules=payload.date_rules,
        page_numbers=payload.page_numbers,
        image_edits=payload.image_edits,
        page_range=payload.page_range,
    )


@router.post(
    "/smart-replace/workspace/apply",
    summary="Apply all pending unified Smart Replace operations in one job",
)
async def workspace_apply(payload: WorkspaceApplyRequest, request: Request) -> dict:
    session_id = get_session_id(request)
    doc = request.app.state.document_store.get(payload.document_id, session_id)
    job_manager = request.app.state.job_manager
    job = job_manager.create_job(
        session_owner=doc.session_owner,
        operation="smart-replace-workspace",
        source_filename=doc.filename,
        source_size_bytes=doc.size_bytes,
        total_pages=doc.page_count or 1,
    )
    job_manager.submit_job(
        job,
        lambda rec: apply_unified_workspace_task(
            rec,
            doc,
            request.app.state.settings,
            text_rules=payload.text_rules,
            date_rules=payload.date_rules,
            excluded_match_ids=payload.excluded_match_ids,
            page_numbers=payload.page_numbers,
            image_edits=payload.image_edits,
            acknowledged_authorized_use=payload.acknowledged_authorized_use,
            page_range=payload.page_range,
            output_filename=payload.output_filename,
        ),
    )
    return job.to_public_dict()


# Keep Literal import check clean if referenced by OpenAPI
__all__ = ["router", "Literal"]
