import { AlertCircle, CheckCircle2, Loader2, RefreshCw } from 'lucide-react';
import { formatBytes } from '../../services/api';
import type { BackendStatusState } from '../../hooks/useBackendStatus';

export function BackendStatusStrip({ status }: { status: BackendStatusState }) {
  const tesseract = status.capabilities?.dependencies.external.tesseract;
  const libreoffice = status.capabilities?.dependencies.external.libreoffice;

  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-2xl border border-dm-border bg-dm-card/90 p-4 sm:px-5"
    >
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3 sm:items-center">
          {status.loading ? (
            <Loader2 className="mt-0.5 h-5 w-5 shrink-0 animate-spin text-dm-accent sm:mt-0" />
          ) : status.online ? (
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-dm-success sm:mt-0" />
          ) : (
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-dm-warning sm:mt-0" />
          )}
          <div className="text-sm">
            <p className="font-semibold text-dm-primary">
              {status.loading
                ? 'Checking DocMorph backend…'
                : status.online
                  ? `Backend API Online · v${status.health?.version}${
                      status.capabilities?.deployment_mode === 'cloud'
                        ? ' · Hosted Cloud Mode'
                        : ''
                    }`
                  : 'Backend API Offline'}
            </p>
            <p className="text-xs text-dm-muted">
              {status.online && status.capabilities
                ? `${
                    status.capabilities.deployment_mode === 'cloud'
                      ? 'Provisional cloud limits'
                      : 'Configured ceiling'
                  }: ${formatBytes(status.capabilities.limits.max_file_size_bytes)}/file · ${status.capabilities.limits.max_pdf_pages.toLocaleString()} pages${
                    typeof status.health?.free_disk_bytes === 'number'
                      ? ` · ${formatBytes(status.health.free_disk_bytes)} free disk`
                      : ''
                  } · In-memory job state`
                : status.error || 'Connecting to /api/v1/health and /api/v1/capabilities'}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          {status.online && (
            <>
              <span
                className={`rounded-full border px-2.5 py-1 font-medium ${
                  tesseract?.available
                    ? 'border-dm-success/30 bg-dm-success/10 text-dm-success'
                    : 'border-dm-warning/30 bg-dm-warning/10 text-dm-warning'
                }`}
              >
                Tesseract: {tesseract?.available ? 'Ready' : 'Not installed'}
              </span>
              <span
                className={`rounded-full border px-2.5 py-1 font-medium ${
                  libreoffice?.available
                    ? 'border-dm-success/30 bg-dm-success/10 text-dm-success'
                    : 'border-dm-warning/30 bg-dm-warning/10 text-dm-warning'
                }`}
              >
                LibreOffice: {libreoffice?.available ? 'Ready' : 'Not installed'}
              </span>
            </>
          )}
          <button
            type="button"
            onClick={status.refresh}
            disabled={status.loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 font-medium text-dm-primary transition hover:border-dm-accent/50 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${status.loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>
    </div>
  );
}
