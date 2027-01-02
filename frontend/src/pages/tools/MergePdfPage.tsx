import { useState } from 'react';
import { ArrowDown, ArrowUp, Merge, Trash2 } from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { ProcessingPanel } from '../../components/processing/ProcessingPanel';
import { ResultsPanel } from '../../components/results/ResultsPanel';
import { LivePreview } from '../../components/preview/LivePreview';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import { cancelJob, deleteDocument, formatBytes, startMergePdfs } from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'merge-pdf')!;

export default function MergePdfPage() {
  const status = useBackendStatus();
  const [files, setFiles] = useState<DocumentInfo[]>([]);
  const [preserveBookmarks, setPreserveBookmarks] = useState(true);
  const [outputName, setOutputName] = useState('docmorph_merged.pdf');
  const [jobId, setJobId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const maxMergeFiles = status.capabilities?.limits.max_merge_files ?? 50;
  const maxCombinedBytes =
    status.capabilities?.limits.max_combined_upload_bytes ?? 1024 * 1024 * 1024;

  const move = (index: number, delta: -1 | 1) => {
    setFiles((prev) => {
      const target = index + delta;
      if (target < 0 || target >= prev.length) return prev;
      const copy = [...prev];
      [copy[index], copy[target]] = [copy[target], copy[index]];
      return copy;
    });
  };

  const removeAt = (docId: string) => {
    void deleteDocument(docId).catch(() => undefined);
    setFiles((prev) => prev.filter((d) => d.document_id !== docId));
  };

  const resetAll = () => {
    files.forEach((d) => void deleteDocument(d.document_id).catch(() => undefined));
    setFiles([]);
    setJobId(null);
    setPreviewUrl(null);
    setError(null);
    resetJob();
  };

  const totalPages = files.reduce((acc, f) => acc + f.page_count, 0);
  const totalBytes = files.reduce((acc, f) => acc + f.size_bytes, 0);

  const handleMerge = async () => {
    setError(null);
    if (files.length < 2) {
      setError('Upload at least 2 files to merge.');
      return;
    }
    try {
      const created = await startMergePdfs({
        document_ids: files.map((f) => f.document_id),
        preserve_bookmarks: preserveBookmarks,
        output_filename: outputName.trim() || undefined,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start merge job.');
    }
  };

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <UploadZone
        accept=".pdf,.docx,.doc,.txt,.md,.png,.jpg,.jpeg,.webp,.tif,.tiff"
        formatsLabel={`PDF, DOCX, DOC, TXT, MD, Images (up to ${maxMergeFiles} files · ${formatBytes(maxCombinedBytes)} total)`}
        multiple
        maxSizeBytes={status.capabilities?.limits.max_file_size_bytes}
        uploadedDocs={files}
        onUploaded={(docs) => {
          setError(null);
          setFiles((prev) => [...prev, ...docs].slice(0, maxMergeFiles));
        }}
      />

      {files.length > 0 && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-dm-primary">
                Merge Queue ({files.length} / {maxMergeFiles})
              </h2>
              <p className="text-xs text-dm-muted">
                Total: {totalPages} pages · {formatBytes(totalBytes)} /{' '}
                {formatBytes(maxCombinedBytes)}
              </p>
            </div>
            <button
              type="button"
              onClick={resetAll}
              className="text-xs font-medium text-dm-muted hover:text-dm-error"
            >
              Clear Queue
            </button>
          </div>

          <ul className="space-y-2">
            {files.map((item, idx) => (
              <li
                key={item.document_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-dm-border bg-dm-secondary/50 px-4 py-3 text-sm"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-dm-accent/15 font-mono text-xs font-semibold text-dm-accent">
                    {idx + 1}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate font-medium text-dm-primary">{item.filename}</p>
                    <p className="text-xs text-dm-muted">
                      {item.page_count} page{item.page_count === 1 ? '' : 's'} ·{' '}
                      {formatBytes(item.size_bytes)}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={idx === 0}
                    onClick={() => move(idx, -1)}
                    aria-label={`Move ${item.filename} up`}
                    className="rounded-lg border border-dm-border bg-dm-card p-1.5 text-dm-primary disabled:opacity-40"
                  >
                    <ArrowUp className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    disabled={idx === files.length - 1}
                    onClick={() => move(idx, 1)}
                    aria-label={`Move ${item.filename} down`}
                    className="rounded-lg border border-dm-border bg-dm-card p-1.5 text-dm-primary disabled:opacity-40"
                  >
                    <ArrowDown className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => removeAt(item.document_id)}
                    aria-label={`Remove ${item.filename}`}
                    className="rounded-lg border border-dm-border bg-dm-card p-1.5 text-dm-muted hover:text-dm-error"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </li>
            ))}
          </ul>

          <div className="grid gap-4 sm:grid-cols-2 sm:items-end">
            <div>
              <label htmlFor="merge-name" className="mb-1 block text-xs font-medium text-dm-muted">
                Output filename
              </label>
              <input
                id="merge-name"
                type="text"
                value={outputName}
                onChange={(e) => setOutputName(e.target.value)}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary focus:border-dm-accent focus:outline-none"
              />
            </div>

            <label className="flex items-center gap-2 pb-2 text-sm text-dm-primary">
              <input
                type="checkbox"
                checked={preserveBookmarks}
                onChange={(e) => setPreserveBookmarks(e.target.checked)}
                className="accent-dm-accent"
              />
              Preserve / add document bookmarks
            </label>
          </div>

          <button
            type="button"
            disabled={files.length < 2}
            onClick={() => void handleMerge()}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft transition hover:opacity-95 disabled:opacity-50"
          >
            <Merge className="h-4 w-4" />
            Merge {files.length} PDFs
          </button>
        </section>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-dm-error/40 bg-dm-error/10 px-4 py-3 text-sm text-dm-error"
        >
          {error}
        </div>
      )}

      {job && job.status !== 'completed' && (
        <ProcessingPanel
          job={job}
          onCancel={() => void cancelJob(job.job_id).catch(() => undefined)}
        />
      )}

      {job && job.status === 'completed' && (
        <ResultsPanel
          job={job}
          onPreview={(url) => setPreviewUrl(url)}
          onReset={resetAll}
          stats={[
            { label: 'Files Merged', value: String(job.metadata.files_merged ?? 0) },
            { label: 'Total Pages', value: String(job.metadata.total_pages ?? 0) },
            {
              label: 'Combined Input',
              value: formatBytes(Number(job.metadata.original_combined_bytes ?? 0)),
            },
            { label: 'Output Size', value: formatBytes(Number(job.metadata.output_size_bytes ?? 0)) },
          ]}
        />
      )}

      {previewUrl && <LivePreview url={previewUrl} title="Merged PDF Preview" />}
    </ToolPageShell>
  );
}
