import { useState } from 'react';
import { Check, FileMinus2, Sparkles } from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { ProcessingPanel } from '../../components/processing/ProcessingPanel';
import { ResultsPanel } from '../../components/results/ResultsPanel';
import { LivePreview } from '../../components/preview/LivePreview';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import { useToast } from '../../components/common/Toast';
import {
  cancelJob,
  deleteDocument,
  detectBlankPages,
  getDocumentPreviewPdfUrl,
  getDocumentThumbnailUrl,
  startRemovePages,
} from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'remove-pages')!;

export default function RemovePagesPage() {
  const status = useBackendStatus();
  const { notify } = useToast();
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [rangeInput, setRangeInput] = useState('');
  const [thumbLimit, setThumbLimit] = useState(24);
  const [detecting, setDetecting] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const resetAll = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(null);
    setSelected(new Set());
    setRangeInput('');
    setJobId(null);
    setPreviewUrl(null);
    setError(null);
    resetJob();
  };

  const togglePage = (pno: number) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(pno)) next.delete(pno);
      else next.add(pno);
      return next;
    });
  };

  const selectAll = () => {
    if (!doc) return;
    setSelected(new Set(Array.from({ length: doc.page_count }, (_, i) => i + 1)));
  };

  const selectOdd = () => {
    if (!doc) return;
    setSelected(new Set(Array.from({ length: doc.page_count }, (_, i) => i + 1).filter((p) => p % 2 === 1)));
  };

  const selectEven = () => {
    if (!doc) return;
    setSelected(new Set(Array.from({ length: doc.page_count }, (_, i) => i + 1).filter((p) => p % 2 === 0)));
  };

  const invertSelection = () => {
    if (!doc) return;
    setSelected((prev) => {
      const next = new Set<number>();
      for (let i = 1; i <= doc.page_count; i++) {
        if (!prev.has(i)) next.add(i);
      }
      return next;
    });
  };

  const handleDetectBlank = async () => {
    if (!doc) return;
    setDetecting(true);
    try {
      const res = await detectBlankPages(doc.document_id);
      if (res.count === 0) {
        notify('No potentially blank pages were detected.', 'info');
      } else {
        setSelected((prev) => new Set([...prev, ...res.blank_pages]));
        notify(`Selected ${res.count} potentially blank page(s): ${res.blank_pages.join(', ')}.`, 'success');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Blank page detection failed.');
    } finally {
      setDetecting(false);
    }
  };

  const handleRemove = async () => {
    if (!doc) return;
    setError(null);
    if (selected.size === 0 && !rangeInput.trim()) {
      setError('Select at least one page or enter a page range to remove.');
      return;
    }
    if (selected.size >= doc.page_count && !rangeInput.trim()) {
      setError('Cannot remove every page from the document. Leave at least one page.');
      return;
    }
    const ok = window.confirm(
      `Remove selected page(s) from "${doc.filename}"? Your original uploaded file will remain intact.`,
    );
    if (!ok) return;

    try {
      const created = await startRemovePages({
        document_id: doc.document_id,
        pages_to_remove: Array.from(selected).sort((a, b) => a - b),
        page_range: rangeInput.trim() || undefined,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start page removal.');
    }
  };

  const visibleCount = doc ? Math.min(doc.page_count, thumbLimit) : 0;

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <UploadZone
        accept=".pdf,.docx,.doc"
        formatsLabel="PDF (native), DOCX/DOC (exports PDF)"
        maxSizeBytes={status.capabilities?.limits.max_file_size_bytes}
        uploadedDocs={doc ? [doc] : []}
        onUploaded={(docs) => {
          setDoc(docs[0]);
          setSelected(new Set());
          setRangeInput('');
          setThumbLimit(24);
          setJobId(null);
          setPreviewUrl(null);
          setError(null);
          resetJob();
        }}
        onRemove={resetAll}
      />

      {doc && !doc.is_encrypted && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          {doc.extension !== '.pdf' && (
            <div className="rounded-xl border border-dm-warning/40 bg-dm-warning/10 p-3 text-xs text-dm-warning">
              Word documents ({doc.extension.toUpperCase()}) use dynamic pagination. DocMorph
              renders pages via LibreOffice and exports an explicit <strong>PDF</strong> rather than
              silently converting or claiming lossless DOCX page removal.
            </div>
          )}

          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={selectAll}
                className="rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary hover:border-dm-accent/50"
              >
                All
              </button>
              <button
                type="button"
                onClick={() => setSelected(new Set())}
                className="rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary hover:border-dm-accent/50"
              >
                None
              </button>
              <button
                type="button"
                onClick={invertSelection}
                className="rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary hover:border-dm-accent/50"
              >
                Invert
              </button>
              <button
                type="button"
                onClick={selectOdd}
                className="rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary hover:border-dm-accent/50"
              >
                Odd
              </button>
              <button
                type="button"
                onClick={selectEven}
                className="rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary hover:border-dm-accent/50"
              >
                Even
              </button>
              <button
                type="button"
                disabled={detecting}
                onClick={() => void handleDetectBlank()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-dm-accent/40 bg-dm-accent/10 px-3 py-1.5 text-xs font-semibold text-dm-accent hover:bg-dm-accent/20"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {detecting ? 'Scanning…' : 'Detect Blank Pages'}
              </button>
            </div>

            <div className="text-xs font-medium text-dm-muted">
              Selected to remove: <strong className="text-dm-error">{selected.size}</strong> ·
              Remaining: <strong className="text-dm-success">{Math.max(0, doc.page_count - selected.size)}</strong>
            </div>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1 sm:max-w-xs">
              <label htmlFor="rp-range" className="mb-1 block text-xs font-medium text-dm-muted">
                Or enter page ranges to remove
              </label>
              <input
                id="rp-range"
                type="text"
                value={rangeInput}
                onChange={(e) => setRangeInput(e.target.value)}
                placeholder="e.g., 1, 3-5, 8"
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary focus:border-dm-accent focus:outline-none"
              />
            </div>
            <button
              type="button"
              onClick={() => void handleRemove()}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft transition hover:opacity-95"
            >
              <FileMinus2 className="h-4 w-4" />
              Remove Selected Pages
            </button>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 md:grid-cols-6">
            {Array.from({ length: visibleCount }, (_, i) => i + 1).map((pno) => {
              const isSelected = selected.has(pno);
              return (
                <button
                  key={pno}
                  type="button"
                  onClick={() => togglePage(pno)}
                  aria-pressed={isSelected}
                  className={`group relative overflow-hidden rounded-xl border p-1.5 text-center transition ${
                    isSelected
                      ? 'border-dm-error bg-dm-error/10 ring-1 ring-dm-error/50'
                      : 'border-dm-border bg-dm-secondary/50 hover:border-dm-accent/50'
                  }`}
                >
                  <div className="relative aspect-[3/4] overflow-hidden rounded-lg bg-white">
                    <img
                      src={getDocumentThumbnailUrl(doc.document_id, pno, 220)}
                      alt={`Page ${pno}`}
                      loading="lazy"
                      className={`h-full w-full object-contain ${isSelected ? 'opacity-50' : ''}`}
                    />
                    {isSelected && (
                      <div className="absolute inset-0 flex items-center justify-center bg-dm-error/20">
                        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-dm-error text-white">
                          <Check className="h-4 w-4" />
                        </span>
                      </div>
                    )}
                  </div>
                  <p className="mt-1.5 font-mono text-[11px] font-medium text-dm-primary">
                    Page {pno}
                  </p>
                </button>
              );
            })}
          </div>

          {doc.page_count > visibleCount && (
            <button
              type="button"
              onClick={() => setThumbLimit((prev) => prev + 24)}
              className="w-full rounded-xl border border-dm-border bg-dm-secondary py-2 text-xs font-semibold text-dm-primary hover:border-dm-accent/50"
            >
              Load More Pages ({doc.page_count - visibleCount} remaining)
            </button>
          )}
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
            { label: 'Original Pages', value: String(job.metadata.original_pages ?? 0) },
            { label: 'Removed', value: String(job.metadata.removed_count ?? 0) },
            { label: 'Remaining', value: String(job.metadata.remaining_pages ?? 0) },
          ]}
        />
      )}

      {previewUrl && doc && (
        <LivePreview
          url={getDocumentPreviewPdfUrl(doc.document_id)}
          compareUrl={previewUrl}
          title="Remove Pages Output Preview"
        />
      )}
    </ToolPageShell>
  );
}
