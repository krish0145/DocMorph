export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  environment: string;
  uptime_seconds: number;
  free_disk_bytes: number;
  job_persistence: string;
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
  job_timeout_seconds: number;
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
  license: string;
  limits: LimitsInfo;
  dependencies: {
    python_packages: Record<string, PythonPackageStatus>;
    external: Record<string, ExternalDependencyStatus>;
  };
  tools: ToolCapability[];
  notes: string[];
}
