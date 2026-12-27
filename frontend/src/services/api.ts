import type {
  CapabilitiesResponse,
  DocumentInfo,
  HealthResponse,
  JobRecord,
  ReplaceRuleInput,
  SmartReplaceAnalysis,
} from '../types/api';

const rawBase = (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/+$/, '');
export const API_BASE_URL = rawBase || '';
export const GITHUB_URL = (import.meta.env.VITE_GITHUB_URL ?? '').trim();

const DEFAULT_CHUNK_SIZE = 5 * 1024 * 1024; // 5 MiB

export class ApiError extends Error {
  code?: string;
  recoveryHint?: string | null;

  constructor(message: string, code?: string, recoveryHint?: string | null) {
    super(message);
    this.code = code;
    this.recoveryHint = recoveryHint;
  }
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    credentials: 'include',
    ...init,
    headers: {
      Accept: 'application/json',
      ...(init?.body && typeof init.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let payload: { message?: string; code?: string; recovery_hint?: string | null } = {};
    try {
      payload = (await response.json()) as typeof payload;
    } catch {
      // fallback to status text
    }
    throw new ApiError(
      payload.message || `Request failed (${response.status})`,
      payload.code,
      payload.recovery_hint,
    );
  }
  return (await response.json()) as T;
}

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return fetchJson<HealthResponse>('/api/v1/health', { signal });
}

export function getCapabilities(signal?: AbortSignal): Promise<CapabilitiesResponse> {
  return fetchJson<CapabilitiesResponse>('/api/v1/capabilities', { signal });
}

export async function uploadFileChunked(
  file: File,
  options: {
    chunkSize?: number;
    onProgress?: (percent: number, loaded: number, total: number) => void;
    signal?: AbortSignal;
  } = {},
): Promise<DocumentInfo> {
  const chunkSize = options.chunkSize || DEFAULT_CHUNK_SIZE;
  const totalChunks = Math.max(1, Math.ceil(file.size / chunkSize));

  const init = await fetchJson<{ upload_id: string }>('/api/v1/uploads/init', {
    method: 'POST',
    signal: options.signal,
    body: JSON.stringify({
      filename: file.name,
      size_bytes: file.size,
      total_chunks: totalChunks,
      content_type: file.type || '',
    }),
  });

  const uploadId = init.upload_id;
  try {
    let loaded = 0;
    for (let index = 0; index < totalChunks; index++) {
      if (options.signal?.aborted) {
        throw new DOMException('Upload cancelled', 'AbortError');
      }
      const start = index * chunkSize;
      const end = Math.min(file.size, start + chunkSize);
      const blob = file.slice(start, end);

      const response = await fetch(`${API_BASE_URL}/api/v1/uploads/${uploadId}/chunks/${index}`, {
        method: 'PUT',
        credentials: 'include',
        body: blob,
        signal: options.signal,
      });
      if (!response.ok) {
        const err = (await response.json().catch(() => ({}))) as { message?: string; code?: string };
        throw new ApiError(err.message || `Failed uploading chunk ${index + 1}`, err.code);
      }
      loaded = end;
      options.onProgress?.(Math.round((loaded / file.size) * 100), loaded, file.size);
    }

    return await fetchJson<DocumentInfo>(`/api/v1/uploads/${uploadId}/complete`, {
      method: 'POST',
      signal: options.signal,
    });
  } catch (err) {
    // Best-effort cleanup of incomplete upload on cancel or failure
    void fetch(`${API_BASE_URL}/api/v1/uploads/${uploadId}`, {
      method: 'DELETE',
      credentials: 'include',
    }).catch(() => undefined);
    throw err;
  }
}

export function getDocumentFileUrl(documentId: string): string {
  return `${API_BASE_URL}/api/v1/documents/${encodeURIComponent(documentId)}/file`;
}

export function getDocumentPreviewPdfUrl(documentId: string): string {
  return `${API_BASE_URL}/api/v1/documents/${encodeURIComponent(documentId)}/preview-pdf`;
}

export function getDocumentThumbnailUrl(documentId: string, page: number, width = 260): string {
  return `${API_BASE_URL}/api/v1/documents/${encodeURIComponent(documentId)}/preview?page=${page}&width=${width}`;
}

export function detectBlankPages(
  documentId: string,
): Promise<{ document_id: string; blank_pages: number[]; count: number }> {
  return fetchJson(`/api/v1/documents/${encodeURIComponent(documentId)}/blank-pages`);
}

export function deleteDocument(documentId: string): Promise<{ deleted: boolean }> {
  return fetchJson(`/api/v1/documents/${encodeURIComponent(documentId)}`, { method: 'DELETE' });
}

export function analyzeSmartReplace(payload: {
  document_id: string;
  rules: ReplaceRuleInput[];
  page_range?: string;
}): Promise<SmartReplaceAnalysis> {
  return fetchJson('/api/v1/smart-replace/analyze', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startSmartReplace(payload: {
  document_id: string;
  rules: ReplaceRuleInput[];
  page_range?: string;
  excluded_match_ids?: string[];
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/smart-replace', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startExtractText(payload: {
  document_id: string;
  mode: 'text_only' | 'text_and_ocr' | 'text_and_images';
  export_format: 'txt' | 'md' | 'docx';
  page_range?: string;
  include_page_separators: boolean;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/extract-text', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startRemovePages(payload: {
  document_id: string;
  pages_to_remove: number[];
  page_range?: string;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/remove-pages', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startMergePdfs(payload: {
  document_ids: string[];
  preserve_bookmarks: boolean;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/merge', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startSplitPdf(payload: {
  document_id: string;
  mode: 'selected' | 'ranges' | 'every_page' | 'every_n' | 'odd' | 'even';
  page_range?: string;
  every_n?: number;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/split', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startConvertFiles(payload: {
  document_ids: string[];
  target_format: string;
  page_range?: string;
  dpi?: number;
  page_size?: 'a4' | 'letter' | 'original';
  orientation?: 'portrait' | 'landscape';
  margin_mm?: number;
  fit_to_page?: boolean;
  quality?: number;
  background_color?: string;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/convert', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startOcr(payload: {
  document_ids: string[];
  language: string;
  export_format: 'txt' | 'docx' | 'pdf';
  page_range?: string;
  grayscale?: boolean;
  denoise?: boolean;
  contrast?: boolean;
  threshold?: boolean;
  deskew?: boolean;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/ocr', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startCompress(payload: {
  document_id: string;
  preset: 'low' | 'balanced' | 'high' | 'custom';
  image_dpi?: number;
  image_quality?: number;
  strip_metadata?: boolean;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/compress', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startOrganize(payload: {
  document_id: string;
  pages: Array<{ source_page: number | null; rotation: number }>;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/organize', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startExtractImages(payload: {
  document_id: string;
  page_range?: string;
  min_dimension?: number;
  deduplicate?: boolean;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/extract-images', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startAddWatermark(payload: {
  document_id: string;
  kind: 'text' | 'image';
  text?: string;
  font_size?: number;
  color_hex?: string;
  opacity?: number;
  rotation?: number;
  position?: 'center' | 'tiled' | 'top_left' | 'top_right' | 'bottom_left' | 'bottom_right';
  watermark_document_id?: string;
  image_scale_pct?: number;
  page_target?: 'all' | 'odd' | 'even' | 'range';
  page_range?: string;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/watermark', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function analyzeSmartDates(payload: {
  document_id: string;
  page_range?: string;
}): Promise<{
  document_type: string;
  total_occurrences: number;
  unique_dates_count: number;
  has_ambiguous: boolean;
  dates: Array<{
    date_text: string;
    format_key: string;
    iso_guess: string | null;
    ambiguous: boolean;
    count: number;
    pages: number[];
    locations: string[];
  }>;
}> {
  return fetchJson('/api/v1/smart-replace/dates/analyze', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startDateReplace(payload: {
  document_id: string;
  replacements: Array<{ old_date: string; new_date?: string; replacement_text?: string }>;
  page_range?: string;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/smart-replace/dates/apply', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startPageNumbers(payload: {
  document_id: string;
  mode: 'add' | 'remove' | 'replace' | 'restart';
  fmt: 'numeric' | 'roman_lower' | 'roman_upper' | 'page_x_of_y' | 'x_of_y';
  start_number: number;
  position: 'header' | 'footer';
  alignment: 'left' | 'center' | 'right';
  font_name: string;
  font_size: number;
  color_hex: string;
  page_range?: string;
  skip_first_page: boolean;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/smart-replace/page-numbers', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function detectImageOcrRegions(payload: {
  document_id: string;
  language?: string;
}): Promise<{
  document_id: string;
  filename: string;
  language: string;
  image_width: number;
  image_height: number;
  regions_count: number;
  warnings: string[];
  regions: Array<{
    region_id: string;
    text: string;
    x: number;
    y: number;
    w: number;
    h: number;
    confidence: number;
    low_confidence: boolean;
  }>;
}> {
  return fetchJson('/api/v1/smart-replace/image-ocr/detect', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function startImageOcrEdit(payload: {
  document_id: string;
  edits: Array<{ x: number; y: number; w: number; h: number; replacement_text: string }>;
  acknowledged_authorized_use: boolean;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/smart-replace/image-ocr/edit', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export interface DiscoveredImage {
  image_key: string;
  source_type: 'pdf' | 'docx' | 'image';
  pages: number[];
  occurrences: number;
  is_shared: boolean;
  width: number;
  height: number;
  format: string;
  size_bytes: number;
  has_alpha: boolean;
  sha256: string;
}

export function discoverWorkspaceImages(documentId: string): Promise<{
  document_id: string;
  document_type: string;
  images_count: number;
  images: DiscoveredImage[];
  warnings: string[];
}> {
  return fetchJson(`/api/v1/smart-replace/workspace/${encodeURIComponent(documentId)}/images`);
}

export function getWorkspaceImageUrl(documentId: string, imageKey: string): string {
  return `${API_BASE_URL}/api/v1/smart-replace/workspace/${encodeURIComponent(documentId)}/images/${encodeURIComponent(imageKey)}`;
}

export function detectWorkspaceImageOcr(payload: {
  document_id: string;
  image_key: string;
  language?: string;
}): Promise<{
  document_id: string;
  image_key: string;
  language: string;
  image_width: number;
  image_height: number;
  regions_count: number;
  raw_word_count?: number;
  sensitivity: { risk_level: string; flagged_categories: string[]; image_edit_blocked: boolean };
  warnings: string[];
  regions: Array<{
    region_id: string;
    text: string;
    x: number;
    y: number;
    w: number;
    h: number;
    confidence: number;
    low_confidence: boolean;
    word_count?: number;
  }>;
}> {
  return fetchJson('/api/v1/smart-replace/workspace/image-ocr/detect', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function analyzeSmartReplaceWorkspace(payload: {
  document_id: string;
  text_rules: Array<Record<string, unknown>>;
  date_rules: Array<Record<string, unknown>>;
  page_numbers: Record<string, unknown> | null;
  image_edits: Array<Record<string, unknown>>;
  page_range?: string;
}): Promise<{
  document_id: string;
  document_type: string;
  expected_output_format: string;
  requires_conversion: boolean;
  text_and_date_analysis: SmartReplaceAnalysis | null;
  detected_dates: Array<{
    date_text: string;
    format_key: string;
    iso_guess: string | null;
    ambiguous: boolean;
    count: number;
    pages: number[];
    locations: string[];
  }>;
  image_edits_summary: Array<{
    image_key: string;
    edits_count: number;
    is_shared: boolean;
    occurrences: number;
    status: string;
    reason: string | null;
  }>;
  page_numbers_enabled: boolean;
  conflicts: string[];
  warnings: string[];
}> {
  return fetchJson('/api/v1/smart-replace/workspace/analyze', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function applySmartReplaceWorkspace(payload: {
  document_id: string;
  text_rules: Array<Record<string, unknown>>;
  date_rules: Array<Record<string, unknown>>;
  excluded_match_ids: string[];
  page_numbers: Record<string, unknown> | null;
  image_edits: Array<Record<string, unknown>>;
  acknowledged_authorized_use: boolean;
  page_range?: string;
  output_filename?: string;
}): Promise<JobRecord> {
  return fetchJson('/api/v1/smart-replace/workspace/apply', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getJob(jobId: string): Promise<JobRecord> {
  return fetchJson(`/api/v1/jobs/${encodeURIComponent(jobId)}`);
}

export function cancelJob(jobId: string): Promise<JobRecord> {
  return fetchJson(`/api/v1/jobs/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' });
}

export function deleteJob(jobId: string): Promise<{ deleted: boolean }> {
  return fetchJson(`/api/v1/jobs/${encodeURIComponent(jobId)}`, { method: 'DELETE' });
}

export function getJobDownloadUrl(jobId: string, filename?: string, inline = false): string {
  const params = new URLSearchParams();
  if (filename?.trim()) params.set('filename', filename.trim());
  if (inline) params.set('inline', 'true');
  const query = params.toString();
  return `${API_BASE_URL}/api/v1/jobs/${encodeURIComponent(jobId)}/download${query ? `?${query}` : ''}`;
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '—';
  if (bytes === 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const exp = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / Math.pow(1024, exp);
  return `${value >= 10 || exp === 0 ? Math.round(value) : value.toFixed(1)} ${units[exp]}`;
}
