import { useState } from 'react';
import { Hash } from 'lucide-react';
import { UploadZone } from '../upload/UploadZone';
import { ProcessingPanel } from '../processing/ProcessingPanel';
import { ResultsPanel } from '../results/ResultsPanel';
import { LivePreview } from '../preview/LivePreview';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import {
  cancelJob,
  deleteDocument,
  getDocumentPreviewPdfUrl,
  startPageNumbers,
} from '../../services/api';
import type { DocumentInfo } from '../../types/api';

export function PageNumbersPanel({ maxFileBytes }: { maxFileBytes?: number }) {
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [mode, setMode] = useState<'add' | 'remove' | 'replace' | 'restart'>('add');
  const [fmt, setFmt] = useState<'numeric' | 'roman_lower' | 'roman_upper' | 'page_x_of_y' | 'x_of_y'>('numeric');
  const [startNum, setStartNum] = useState(1);
  const [position, setPosition] = useState<'header' | 'footer'>('footer');
  const [alignment, setAlignment] = useState<'left' | 'center' | 'right'>('center');
  const [fontName, setFontName] = useState('helv');
  const [fontSize, setFontSize] = useState(10);
  const [colorHex, setColorHex] = useState('#334155');
  const [pageRange, setPageRange] = useState('');
  const [skipFirst, setSkipFirst] = useState(false);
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

  const handleApply = async () => {
    if (!doc) return;
    setError(null);
    setPreviewUrl(null);
    try {
      const created = await startPageNumbers({
        document_id: doc.document_id,
        mode,
        fmt,
        start_number: startNum,
        position,
        alignment,
        font_name: fontName,
        font_size: fontSize,
        color_hex: colorHex,
        page_range: pageRange.trim() || undefined,
        skip_first_page: skipFirst,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Page numbering failed.');
    }
  };

  return (
    <div className="space-y-6">
      <UploadZone
        accept=".pdf,.docx,.doc"
        formatsLabel="PDF (margin-band detection), DOCX/DOC (native Word PAGE fields)"
        maxSizeBytes={maxFileBytes}
        uploadedDocs={doc ? [doc] : []}
        onUploaded={(docs) => {
          setDoc(docs[0]);
          setJobId(null);
          setPreviewUrl(null);
          resetJob();
        }}
        onRemove={resetAll}
      />

      {doc && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <div className="flex items-start gap-3">
            <Hash className="mt-0.5 h-5 w-5 text-dm-accent" />
            <div>
              <h2 className="text-base font-semibold text-dm-primary">Smart Page Numbers</h2>
              <p className="text-xs text-dm-muted">
                PDFs inspect only isolated top/bottom 10% margin bands so body numbers are untouched.
                Word documents use native automatic <code>PAGE</code> / <code>NUMPAGES</code> XML
                fields.
              </p>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">Action</label>
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value as typeof mode)}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
              >
                <option value="add">Add page numbers</option>
                <option value="replace">Replace existing</option>
                <option value="restart">Restart numbering</option>
                <option value="remove">Remove page numbers</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">Format</label>
              <select
                value={fmt}
                onChange={(e) => setFmt(e.target.value as typeof fmt)}
                disabled={mode === 'remove'}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary disabled:opacity-50"
              >
                <option value="numeric">1, 2, 3</option>
                <option value="roman_lower">i, ii, iii</option>
                <option value="roman_upper">I, II, III</option>
                <option value="page_x_of_y">Page 1 of N</option>
                <option value="x_of_y">1 / N</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">Start number</label>
              <input
                type="number"
                min={1}
                value={startNum}
                disabled={mode === 'remove'}
                onChange={(e) => setStartNum(Math.max(1, Number(e.target.value) || 1))}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary disabled:opacity-50"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">Position</label>
              <select
                value={position}
                onChange={(e) => setPosition(e.target.value as typeof position)}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
              >
                <option value="footer">Footer</option>
                <option value="header">Header</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">Alignment</label>
              <select
                value={alignment}
                onChange={(e) => setAlignment(e.target.value as typeof alignment)}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
              >
                <option value="left">Left</option>
                <option value="center">Center</option>
                <option value="right">Right</option>
              </select>
            </div>
            {doc.extension === '.pdf' && (
              <div>
                <label className="mb-1 block text-xs font-medium text-dm-muted">Font</label>
                <select
                  value={fontName}
                  onChange={(e) => setFontName(e.target.value)}
                  className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                >
                  <option value="helv">Helvetica (Sans)</option>
                  <option value="tiro">Times (Serif)</option>
                  <option value="cour">Courier (Mono)</option>
                </select>
              </div>
            )}
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">
                Font size: {fontSize}pt
              </label>
              <input
                type="range"
                min={8}
                max={20}
                value={fontSize}
                onChange={(e) => setFontSize(Number(e.target.value))}
                className="w-full accent-dm-accent"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">Color</label>
              <input
                type="color"
                value={colorHex}
                onChange={(e) => setColorHex(e.target.value)}
                className="h-9 w-full rounded border border-dm-border bg-dm-bg p-0.5"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            {doc.extension === '.pdf' && (
              <input
                type="text"
                value={pageRange}
                onChange={(e) => setPageRange(e.target.value)}
                placeholder="Target pages (optional, e.g. 2-6)"
                className="w-60 rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
              />
            )}
            <label className="inline-flex items-center gap-2 text-sm text-dm-primary">
              <input
                type="checkbox"
                checked={skipFirst}
                onChange={(e) => setSkipFirst(e.target.checked)}
                className="accent-dm-accent"
              />
              Skip first page
            </label>
          </div>

          <button
            type="button"
            onClick={() => void handleApply()}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft"
          >
            <Hash className="h-4 w-4" />
            Apply Page Numbering
          </button>
        </section>
      )}

      {error && (
        <div role="alert" className="rounded-xl border border-dm-error/40 bg-dm-error/10 px-4 py-3 text-sm text-dm-error">
          {error}
        </div>
      )}

      {job && job.status !== 'completed' && (
        <ProcessingPanel job={job} onCancel={() => void cancelJob(job.job_id).catch(() => undefined)} />
      )}

      {job && job.status === 'completed' && (
        <ResultsPanel
          job={job}
          onPreview={(url) => setPreviewUrl(url)}
          onReset={resetAll}
          stats={[
            { label: 'Mode', value: String(job.metadata.mode ?? mode) },
            { label: 'Removed', value: String(job.metadata.removed_count ?? 0) },
            { label: 'Added', value: String(job.metadata.added_count ?? 0) },
            { label: 'Native Word Fields', value: job.metadata.native_word_fields ? 'Yes' : 'No' },
          ]}
        />
      )}

      {previewUrl && doc && (
        <LivePreview
          url={getDocumentPreviewPdfUrl(doc.document_id)}
          compareUrl={previewUrl}
          title="Page Numbering Preview"
        />
      )}
    </div>
  );
}
