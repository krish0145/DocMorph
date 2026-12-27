import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Download, Eye, RotateCcw } from 'lucide-react';
import { formatBytes, getJobDownloadUrl } from '../../services/api';
import type { JobRecord } from '../../types/api';

interface ResultsPanelProps {
  job: JobRecord;
  stats?: Array<{ label: string; value: string | number }>;
  onPreview?: (downloadUrl: string) => void;
  onReset: () => void;
}

export function ResultsPanel({ job, stats = [], onPreview, onReset }: ResultsPanelProps) {
  const [customName, setCustomName] = useState(job.output?.filename ?? '');
  const isPdf = (job.output?.media_type ?? '').includes('pdf');
  const noChanges = Boolean(job.metadata.no_changes);
  const downloadUrl = getJobDownloadUrl(job.job_id, customName || undefined, false);
  const inlineUrl = getJobDownloadUrl(job.job_id, undefined, true);

  return (
    <div
      className={`space-y-5 rounded-2xl border bg-dm-card p-5 sm:p-6 ${
        noChanges ? 'border-dm-warning/45' : 'border-dm-success/35'
      }`}
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <div
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${
              noChanges
                ? 'bg-dm-warning/15 text-dm-warning'
                : 'bg-dm-success/15 text-dm-success'
            }`}
          >
            {noChanges ? (
              <AlertTriangle className="h-5 w-5" aria-hidden="true" />
            ) : (
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
            )}
          </div>
          <div>
            <h3 className="text-lg font-semibold text-dm-primary">
              {noChanges ? 'No Matching Text Found' : 'Processing Complete'}
            </h3>
            <p className="text-xs text-dm-muted">
              {noChanges
                ? 'Zero replacements were applied. Original file preserved untouched.'
                : job.output?.filename}
              {job.output?.size_bytes != null ? ` · ${formatBytes(job.output.size_bytes)}` : ''}
              {job.elapsed_seconds !== null ? ` · ${job.elapsed_seconds.toFixed(2)}s` : ''}
            </p>
          </div>
        </div>
      </div>

      {stats.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {stats.map((stat) => (
            <div
              key={stat.label}
              className="rounded-xl border border-dm-border bg-dm-secondary/60 px-3.5 py-2.5"
            >
              <p className="text-[11px] uppercase tracking-wider text-dm-muted">{stat.label}</p>
              <p className="mt-0.5 font-mono text-sm font-semibold text-dm-primary">{stat.value}</p>
            </div>
          ))}
        </div>
      )}

      {job.warnings.length > 0 && (
        <div className="rounded-xl border border-dm-warning/40 bg-dm-warning/10 p-3.5">
          <div className="mb-1.5 flex items-center gap-2 text-xs font-semibold text-dm-warning">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            Warnings ({job.warnings.length})
          </div>
          <ul className="list-disc space-y-1 pl-5 text-xs text-dm-primary">
            {job.warnings.map((w, idx) => (
              <li key={idx}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="flex-1">
          <label
            htmlFor={`output-name-${job.job_id}`}
            className="mb-1 block text-xs font-medium text-dm-muted"
          >
            Output filename
          </label>
          <input
            id={`output-name-${job.job_id}`}
            type="text"
            value={customName}
            onChange={(e) => setCustomName(e.target.value)}
            placeholder={job.output?.filename ?? 'output'}
            className="w-full rounded-xl border border-dm-border bg-dm-bg px-3.5 py-2 text-sm text-dm-primary focus:border-dm-accent focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap gap-2">
          {isPdf && onPreview && (
            <button
              type="button"
              onClick={() => onPreview(inlineUrl)}
              className="inline-flex items-center gap-2 rounded-xl border border-dm-border bg-dm-secondary px-4 py-2.5 text-sm font-semibold text-dm-primary transition hover:border-dm-accent/60"
            >
              <Eye className="h-4 w-4" />
              Preview Output
            </button>
          )}
          <a
            href={downloadUrl}
            download={customName || job.output?.filename}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-5 py-2.5 text-sm font-semibold text-white shadow-soft transition hover:opacity-95"
          >
            <Download className="h-4 w-4" />
            Download
          </a>
          <button
            type="button"
            onClick={onReset}
            className="inline-flex items-center gap-2 rounded-xl border border-dm-border bg-dm-card px-4 py-2.5 text-sm font-medium text-dm-muted transition hover:text-dm-primary"
          >
            <RotateCcw className="h-4 w-4" />
            Process Another
          </button>
        </div>
      </div>
    </div>
  );
}
