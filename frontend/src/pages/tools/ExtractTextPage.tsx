import { useState } from 'react';
import { Copy, FileText, Search } from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { ProcessingPanel } from '../../components/processing/ProcessingPanel';
import { ResultsPanel } from '../../components/results/ResultsPanel';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import { useToast } from '../../components/common/Toast';
import { cancelJob, deleteDocument, startExtractText } from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'extract-text')!;

export default function ExtractTextPage() {
  const status = useBackendStatus();
  const { notify } = useToast();
  const hasTesseract = Boolean(status.capabilities?.dependencies.external.tesseract?.available);

  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [mode, setMode] = useState<'text_only' | 'text_and_ocr' | 'text_and_images'>('text_only');
  const [exportFormat, setExportFormat] = useState<'txt' | 'md' | 'docx'>('txt');
  const [pageRange, setPageRange] = useState('');
  const [separators, setSeparators] = useState(true);
  const [jobId, setJobId] = useState<string | null>(null);
  const [editedText, setEditedText] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const resetAll = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(null);
    setJobId(null);
    setEditedText(null);
    setError(null);
    resetJob();
  };

  const handleExtract = async () => {
    if (!doc) return;
    setError(null);
    setEditedText(null);
    try {
      const created = await startExtractText({
        document_id: doc.document_id,
        mode,
        export_format: exportFormat,
        page_range: pageRange.trim() || undefined,
        include_page_separators: separators,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start extraction.');
    }
  };

  const previewText =
    editedText ?? (typeof job?.metadata.preview_text === 'string' ? job.metadata.preview_text : '');

  const matchCount =
    searchTerm.trim() && previewText
      ? previewText.toLowerCase().split(searchTerm.trim().toLowerCase()).length - 1
      : 0;

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <UploadZone
        accept=".pdf,.docx,.doc,.txt,.md"
        formatsLabel="PDF, DOCX, DOC, TXT, MD"
        maxSizeBytes={status.capabilities?.limits.max_file_size_bytes}
        uploadedDocs={doc ? [doc] : []}
        onUploaded={(docs) => {
          setDoc(docs[0]);
          setJobId(null);
          setEditedText(null);
          setError(null);
          resetJob();
        }}
        onRemove={resetAll}
      />

      {doc && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <h2 className="text-base font-semibold text-dm-primary">Extraction Settings</h2>

          <div className="grid gap-3 md:grid-cols-3">
            <button
              type="button"
              onClick={() => setMode('text_only')}
              className={`rounded-xl border p-4 text-left transition ${
                mode === 'text_only'
                  ? 'border-dm-accent bg-dm-accent/10'
                  : 'border-dm-border bg-dm-secondary/50 hover:border-dm-accent/40'
              }`}
            >
              <p className="text-sm font-semibold text-dm-primary">Mode A — Text Only</p>
              <p className="mt-1 text-xs text-dm-muted">
                Extract searchable text in reading order, ignoring embedded images.
              </p>
            </button>

            <button
              type="button"
              disabled={!hasTesseract}
              onClick={() => setMode('text_and_ocr')}
              className={`rounded-xl border p-4 text-left transition ${
                !hasTesseract
                  ? 'border-dm-border bg-dm-secondary/30 opacity-60 cursor-not-allowed'
                  : mode === 'text_and_ocr'
                    ? 'border-dm-accent bg-dm-accent/10'
                    : 'border-dm-border bg-dm-secondary/50 hover:border-dm-accent/40'
              }`}
            >
              <p className="text-sm font-semibold text-dm-primary">Mode B — Text + OCR</p>
              <p className="mt-1 text-xs text-dm-muted">
                {hasTesseract
                  ? 'Runs local Tesseract OCR only on scanned/image pages (no duplicate text).'
                  : 'Install Tesseract OCR to enable scanned-page OCR extraction.'}
              </p>
            </button>

            <button
              type="button"
              onClick={() => setMode('text_and_images')}
              className={`rounded-xl border p-4 text-left transition ${
                mode === 'text_and_images'
                  ? 'border-dm-accent bg-dm-accent/10'
                  : 'border-dm-border bg-dm-secondary/50 hover:border-dm-accent/40'
              }`}
            >
              <p className="text-sm font-semibold text-dm-primary">Mode C — Text + Images</p>
              <p className="mt-1 text-xs text-dm-muted">
                Bundle extracted text, embedded images, and JSON manifest in a ZIP archive.
              </p>
            </button>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="et-format" className="mb-1 block text-xs font-medium text-dm-muted">
                Export format
              </label>
              <select
                id="et-format"
                value={exportFormat}
                onChange={(e) => setExportFormat(e.target.value as 'txt' | 'md' | 'docx')}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary focus:border-dm-accent focus:outline-none"
              >
                <option value="txt">Plain Text (.txt)</option>
                <option value="md">Markdown (.md)</option>
                <option value="docx">Word Document (.docx)</option>
              </select>
            </div>

            {doc.extension === '.pdf' && (
              <div>
                <label htmlFor="et-pages" className="mb-1 block text-xs font-medium text-dm-muted">
                  Pages (optional, blank = all {doc.page_count})
                </label>
                <input
                  id="et-pages"
                  type="text"
                  value={pageRange}
                  onChange={(e) => setPageRange(e.target.value)}
                  placeholder="e.g., 1-5, 8"
                  className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary focus:border-dm-accent focus:outline-none"
                />
              </div>
            )}

            <label className="flex items-center gap-2 self-end pb-2 text-sm text-dm-primary">
              <input
                type="checkbox"
                checked={separators}
                onChange={(e) => setSeparators(e.target.checked)}
                className="accent-dm-accent"
              />
              Include page-number separators
            </label>
          </div>

          <button
            type="button"
            onClick={() => void handleExtract()}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft transition hover:opacity-95"
          >
            <FileText className="h-4 w-4" />
            Extract Text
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
        <>
          <ResultsPanel
            job={job}
            onReset={resetAll}
            stats={[
              { label: 'Pages', value: String(job.metadata.pages_processed ?? 0) },
              { label: 'Words', value: Number(job.metadata.word_count ?? 0).toLocaleString() },
              { label: 'Characters', value: Number(job.metadata.char_count ?? 0).toLocaleString() },
              { label: 'Images Bundled', value: String(job.metadata.images_extracted ?? 0) },
            ]}
          />

          <section className="space-y-3 rounded-2xl border border-dm-border bg-dm-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-dm-primary">
                Extracted Text Preview (Editable scratchpad)
              </h2>
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-dm-muted" />
                  <input
                    type="search"
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                    placeholder="Search extracted…"
                    className="w-40 rounded-lg border border-dm-border bg-dm-bg py-1.5 pl-8 pr-2 text-xs text-dm-primary focus:border-dm-accent focus:outline-none"
                  />
                </div>
                {searchTerm.trim() && (
                  <span className="text-xs text-dm-accent">{matchCount} match(es)</span>
                )}
                <button
                  type="button"
                  onClick={() => {
                    void navigator.clipboard.writeText(previewText);
                    notify('Copied extracted text to clipboard.', 'success');
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary hover:border-dm-accent/50"
                >
                  <Copy className="h-3.5 w-3.5" />
                  Copy
                </button>
              </div>
            </div>

            <textarea
              value={previewText}
              onChange={(e) => setEditedText(e.target.value)}
              rows={12}
              className="w-full rounded-xl border border-dm-border bg-dm-bg p-4 font-mono text-xs leading-relaxed text-dm-primary focus:border-dm-accent focus:outline-none"
            />
            {Boolean(job.metadata.preview_truncated) && (
              <p className="text-xs text-dm-muted">
                Preview shows the first 20,000 characters. Download the output file for the complete
                extracted text.
              </p>
            )}
          </section>
        </>
      )}
    </ToolPageShell>
  );
}
