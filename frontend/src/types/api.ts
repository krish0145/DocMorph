export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  environment?: string;
  uptime_seconds?: number;
  free_disk_bytes?: number;
  job_persistence?: string;
}

export interface LimitsInfo {
  max_file_size_bytes: number;
  max_combined_upload_bytes: number;
  max_pdf_pages: number;
  max_merge_files: number;
  max_ocr_pages: number;
  chunk_size_bytes: number;
  output_ttl_seconds: number;
  upload_ttl_seconds: number;
  max_workers: number;
  max_concurrent_heavy_jobs?: number;
  max_queued_jobs?: number;
  max_docs_per_session?: number;
  max_runtime_storage_bytes?: number;
  job_timeout_seconds: number;
  rate_limit_enabled?: boolean;
  daily_usage_limit: string;
}

export interface PythonPackageStatus {
  available: boolean;
  version: string | null;
}

export interface ExternalDependencyStatus {
  available: boolean;
  optional?: boolean;
  languages?: string[];
  required_for: string[];
  install_hint: string;
}

export interface ToolCapability {
  id: string;
  name: string;
  phase: number;
  implemented: boolean;
  available: boolean;
  status_label: string;
  missing_dependencies: string[];
}

export interface CapabilitiesResponse {
  app: string;
  tagline: string;
  version: string;
  deployment_mode?: 'local' | 'cloud';
  source_url?: string;
  license: string;
  limits: LimitsInfo;
  dependencies: {
    python_packages: Record<string, PythonPackageStatus>;
    external: Record<string, ExternalDependencyStatus>;
  };
  tools: ToolCapability[];
  notes: string[];
}

export interface DocumentInfo {
  document_id: string;
  filename: string;
  extension: string;
  media_type: string;
  size_bytes: number;
  page_count: number;
  is_encrypted: boolean;
  has_searchable_text: boolean;
  scanned_page_count: number;
  created_at: number;
  metadata: Record<string, unknown>;
}

export interface JobOutputInfo {
  filename: string;
  size_bytes: number | null;
  media_type: string | null;
}

export type JobStatusValue =
  | 'uploading'
  | 'queued'
  | 'validating'
  | 'processing'
  | 'finalizing'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | 'expired';

export interface JobRecord {
  job_id: string;
  operation: string;
  source_filename: string;
  source_size_bytes: number;
  status: JobStatusValue;
  stage: string;
  progress_percent: number | null;
  processed_pages: number;
  total_pages: number;
  created_at: number;
  elapsed_seconds: number | null;
  estimated_remaining_seconds: number | null;
  warnings: string[];
  error_code: string | null;
  error_message: string | null;
  recovery_hint: string | null;
  cancelled: boolean;
  output: JobOutputInfo | null;
  metadata: Record<string, unknown>;
}

export interface ReplaceRuleInput {
  rule_id: string;
  find_text: string;
  replace_text: string;
  case_sensitive: boolean;
  whole_word: boolean;
}

export interface SmartReplaceMatch {
  match_id: string;
  rule_id: string;
  page: number;
  location?: string;
  matched_text: string;
  replace_text: string;
  context: string;
  safety: 'safe' | 'warning' | 'skipped';
  warnings: string[];
  rotated?: boolean;
  font_name?: string;
  font_size?: number;
  color?: string;
}

export interface SmartReplaceAnalysis {
  document_type: 'pdf' | 'docx';
  total_pages: number;
  pages_analyzed: number;
  matches_count: number;
  rule_counts?: Record<string, number>;
  pages_with_matches: number[];
  scanned_pages: number[];
  matches: SmartReplaceMatch[];
  warnings: string[];
}
