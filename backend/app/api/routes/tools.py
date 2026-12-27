"""Phase 2 core document-processing API endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.core.session import get_session_id
from app.services.file_converter import OrientationPreset, PageSizePreset, convert_files_task
from app.services.page_remover import remove_pages_task
from app.services.pdf_merger import merge_pdfs_task
from app.services.pdf_splitter import SplitMode, split_pdf_task
from app.services.smart_replace import (
    ReplaceRule,
    analyze_document_matches,
    smart_replace_task,
)
from app.services.text_extractor import ExportFormat, ExtractMode, extract_text_task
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


# Keep Literal import check clean if referenced by OpenAPI
__all__ = ["router", "Literal"]
