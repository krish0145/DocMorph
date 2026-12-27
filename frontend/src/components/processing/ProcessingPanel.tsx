import { AlertTriangle, CheckCircle2, Loader2, XCircle } from 'lucide-react';
import { formatBytes } from '../../services/api';
import type { JobRecord } from '../../types/api';

interface ProcessingPanelProps {
  job: JobRecord;
  onCancel?: () => void;
}

export function ProcessingPanel({ job, onCancel }: ProcessingPanelProps) {
  const active =
    job.status === 'queued' ||
    job.status === 'uploading' ||
    job.status === 'validating' ||
    job.status === 'processing' ||
    job.status === 'finalizing';
  const indeterminate = active && (job.progress_percent === null || job.total_pages <= 0);

  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          {active ? (
            <Loader2 className="mt-0.5 h-5 w-5 shrink-0 animate-spin text-dm-accent" />
          ) : job.status === 'completed' ? (
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-dm-success" />
          ) : job.status === 'cancelled' ? (
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-dm-warning" />
          ) : (
            <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-dm-error" />
          )}
          <div>
            <p className="font-semibold text-dm-primary">
              {job.stage} {active && job.progress_percent !== null ? `(${job.progress_percent}%)` : ''}
            </p>
            <p className="text-xs text-dm-muted">
              {job.source_filename}
              {job.source_size_bytes > 0 ? ` · ${formatBytes(job.source_size_bytes)}` : ''}
              {job.total_pages > 0 ? ` · ${job.processed_pages} / ${job.total_pages} items` : ''}
              {job.elapsed_seconds !== null ? ` · ${job.elapsed_seconds.toFixed(1)}s elapsed` : ''}
              {job.estimated_remaining_seconds !== null
                ? ` · ~${job.estimated_remaining_seconds.toFixed(0)}s remaining`
                : ''}
            </p>
          </div>
        </div>

        {active && onCancel && (
          <button
            type="button"
            onClick={onCancel}
            className="inline-flex items-center justify-center rounded-lg border border-dm-border bg-dm-secondary px-3.5 py-2 text-xs font-semibold text-dm-primary transition hover:border-dm-error/50 hover:text-dm-error"
          >
            Cancel Job
          </button>
        )}
      </div>

      {active && (
        <div className="mt-4 h-2.5 w-full overflow-hidden rounded-full bg-dm-secondary">
          {indeterminate ? (
            <div className="h-full w-1/3 animate-pulse rounded-full bg-gradient-to-r from-dm-accent to-dm-violet" />
          ) : (
            <div
              className="h-full rounded-full bg-gradient-to-r from-dm-accent to-dm-violet transition-all duration-200"
              style={{ width: `${Math.min(100, Math.max(2, job.progress_percent ?? 0))}%` }}
            />
          )}
        </div>
      )}

      {job.status === 'failed' && job.error_message && (
        <div className="mt-4 rounded-xl border border-dm-error/40 bg-dm-error/10 p-3.5 text-sm text-dm-error">
          <p className="font-semibold">{job.error_message}</p>
          {job.recovery_hint && <p className="mt-1 text-xs opacity-90">{job.recovery_hint}</p>}
        </div>
      )}
    </div>
  );
}
