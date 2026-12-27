import { useState } from 'react';
import { Scissors } from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { ProcessingPanel } from '../../components/processing/ProcessingPanel';
import { ResultsPanel } from '../../components/results/ResultsPanel';
import { LivePreview } from '../../components/preview/LivePreview';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import { cancelJob, deleteDocument, getDocumentPreviewPdfUrl, startSplitPdf } from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'split-pdf')!;
type SplitMode = 'selected' | 'ranges' | 'every_page' | 'every_n' | 'odd' | 'even';

const MODES: Array<{ id: SplitMode; label: string; desc: string }> = [
  { id: 'selected', label: 'Selected → 1 PDF', desc: 'Combine chosen pages into one PDF' },
  { id: 'ranges', label: 'Custom Ranges → ZIP', desc: 'Each range exported as a separate PDF' },
  { id: 'every_page', label: 'Every Page → ZIP', desc: '1 PDF per page inside a ZIP' },
  { id: 'every_n', label: 'Every N Pages → ZIP', desc: 'Fixed-size page chunks' },
  { id: 'odd', label: 'Odd Pages', desc: 'Pages 1, 3, 5… into one PDF' },
  { id: 'even', label: 'Even Pages', desc: 'Pages 2, 4, 6… into one PDF' },
];

export default function SplitPdfPage() {
  const status = useBackendStatus();
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [mode, setMode] = useState<SplitMode>('ranges');
  const [pageRange, setPageRange] = useState('');
  const [everyN, setEveryN] = useState(2);
  const [jobId, setJobId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const resetAll = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(null);
    setJobId(null);
    setPreviewUrl(null);
    setError(null);
    resetJob();
  };

  const handleSplit = async () => {
    if (!doc) return;
    setError(null);
    if ((mode === 'selected' || mode === 'ranges') && !pageRange.trim()) {
      setError('Enter a page range expression (for example: 1-3, 4-6).');
      return;
    }
    try {
      const created = await startSplitPdf({
        document_id: doc.document_id,
        mode,
        page_range: pageRange.trim() || undefined,
        every_n: everyN,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start split job.');
    }
  };

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <UploadZone
        accept=".pdf,.docx,.doc"
        formatsLabel="PDF (native), DOCX/DOC (exports PDF)"
        maxSizeBytes={status.capabilities?.limits.max_file_size_bytes}
        uploadedDocs={doc ? [doc] : []}
        onUploaded={(docs) => {
          setDoc(docs[0]);
          setJobId(null);
          setPreviewUrl(null);
          setError(null);
          resetJob();
        }}
        onRemove={resetAll}
      />

      {doc && !doc.is_encrypted && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <h2 className="text-base font-semibold text-dm-primary">Split Mode</h2>

          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            {MODES.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setMode(m.id)}
                className={`rounded-xl border p-3.5 text-left transition ${
                  mode === m.id
                    ? 'border-dm-accent bg-dm-accent/10'
                    : 'border-dm-border bg-dm-secondary/50 hover:border-dm-accent/40'
                }`}
              >
                <p className="text-sm font-semibold text-dm-primary">{m.label}</p>
                <p className="mt-0.5 text-xs text-dm-muted">{m.desc}</p>
              </button>
            ))}
          </div>

          {(mode === 'selected' || mode === 'ranges') && (
            <div className="max-w-sm">
              <label htmlFor="sp-range" className="mb-1 block text-xs font-medium text-dm-muted">
                Page ranges (total {doc.page_count} pages)
              </label>
              <input
                id="sp-range"
                type="text"
                value={pageRange}
                onChange={(e) => setPageRange(e.target.value)}
                placeholder={mode === 'ranges' ? 'e.g., 1-2, 3-5, 6' : 'e.g., 1, 3-5'}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary focus:border-dm-accent focus:outline-none"
              />
            </div>
          )}

          {mode === 'every_n' && (
            <div className="max-w-xs">
              <label htmlFor="sp-n" className="mb-1 block text-xs font-medium text-dm-muted">
                Pages per output PDF
              </label>
              <input
                id="sp-n"
                type="number"
                min={1}
                max={doc.page_count}
                value={everyN}
                onChange={(e) => setEveryN(Math.max(1, Number(e.target.value) || 1))}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary focus:border-dm-accent focus:outline-none"
              />
            </div>
          )}

          <button
            type="button"
            onClick={() => void handleSplit()}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft transition hover:opacity-95"
          >
            <Scissors className="h-4 w-4" />
            Split PDF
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
            { label: 'Mode', value: String(job.metadata.mode ?? mode) },
            { label: 'Original Pages', value: String(job.metadata.original_pages ?? 0) },
            { label: 'Files Created', value: String(job.metadata.output_files_count ?? 1) },
            { label: 'Package', value: job.metadata.is_zip ? 'ZIP Archive' : 'Single PDF' },
          ]}
        />
      )}

      {doc && !doc.is_encrypted && (
        <LivePreview
          url={previewUrl ?? getDocumentPreviewPdfUrl(doc.document_id)}
          title="Split Document Preview"
        />
      )}
    </ToolPageShell>
  );
}
