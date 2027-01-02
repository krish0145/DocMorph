import { useState } from 'react';
import { Copy, ScanText } from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { ProcessingPanel } from '../../components/processing/ProcessingPanel';
import { ResultsPanel } from '../../components/results/ResultsPanel';
import { LivePreview } from '../../components/preview/LivePreview';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useDeploymentInfo } from '../../hooks/useDeploymentInfo';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import { useToast } from '../../components/common/Toast';
import { cancelJob, deleteDocument, startOcr } from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'ocr-scanner')!;

const LANG_LABELS: Record<string, string> = {
  eng: 'English (eng)',
  hin: 'Hindi (hin)',
  guj: 'Gujarati (guj)',
};

export default function OcrScannerPage() {
  const status = useBackendStatus();
  const deployment = useDeploymentInfo();
  const { notify } = useToast();
  const installedLangs = (
    status.capabilities?.dependencies.external.tesseract?.languages ?? []
  ).filter((l) => l !== 'osd');

  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [selectedLangs, setSelectedLangs] = useState<string[]>(['eng']);
  const [exportFormat, setExportFormat] = useState<'txt' | 'docx' | 'pdf'>('pdf');
  const [pageRange, setPageRange] = useState('');
  const [prep, setPrep] = useState({
    grayscale: false,
    denoise: false,
    contrast: false,
    threshold: false,
    deskew: false,
  });
  const [editedText, setEditedText] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const toggleLang = (code: string) => {
    setSelectedLangs((prev) => {
      if (prev.includes(code)) {
        return prev.length > 1 ? prev.filter((c) => c !== code) : prev;
      }
      return [...prev, code];
    });
  };

  const resetAll = () => {
    docs.forEach((d) => void deleteDocument(d.document_id).catch(() => undefined));
    setDocs([]);
    setEditedText(null);
    setJobId(null);
    setPreviewUrl(null);
    setError(null);
    resetJob();
  };

  const handleRun = async () => {
    if (docs.length === 0) return;
    setError(null);
    setEditedText(null);
    setPreviewUrl(null);
    try {
      const created = await startOcr({
        document_ids: docs.map((d) => d.document_id),
        language: selectedLangs.join('+'),
        export_format: exportFormat,
        page_range: pageRange.trim() || undefined,
        ...prep,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start OCR job.');
    }
  };

  const previewText =
    editedText ?? (typeof job?.metadata.preview_text === 'string' ? job.metadata.preview_text : '');

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <UploadZone
        accept=".pdf,.docx,.doc,.png,.jpg,.jpeg,.tif,.tiff,.webp"
        formatsLabel="PDF, DOCX, DOC, PNG, JPG, TIFF, WEBP"
        multiple
        maxSizeBytes={status.capabilities?.limits.max_file_size_bytes}
        uploadedDocs={docs}
        onUploaded={(added) => {
          setDocs((prev) => {
            const firstExt = added[0]?.extension;
            if (firstExt === '.pdf' || firstExt === '.docx' || firstExt === '.doc') {
              return [added[0]];
            }
            return [
              ...prev.filter(
                (d) => d.extension !== '.pdf' && d.extension !== '.docx' && d.extension !== '.doc',
              ),
              ...added,
            ].slice(0, 50);
          });
          setJobId(null);
          setPreviewUrl(null);
          setEditedText(null);
          resetJob();
        }}
      />

      {docs.length > 0 && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-dm-primary">OCR Settings</h2>
              <p className="text-xs text-dm-muted">
                {docs.length === 1 ? docs[0].filename : `${docs.length} images queued`} ·{' '}
                {deployment.isCloud ? 'Server' : 'Local'} Tesseract OCR
              </p>
            </div>
            <button
              type="button"
              onClick={resetAll}
              className="text-xs font-medium text-dm-muted hover:text-dm-error"
            >
              Clear Files
            </button>
          </div>

          <div>
            <p className="mb-2 text-xs font-medium text-dm-muted">
              Installed OCR languages (combine multiple if mixed-language):
            </p>
            <div className="flex flex-wrap gap-2">
              {installedLangs.map((code) => {
                const active = selectedLangs.includes(code);
                return (
                  <button
                    key={code}
                    type="button"
                    onClick={() => toggleLang(code)}
                    className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                      active
                        ? 'border-dm-accent bg-dm-accent text-white'
                        : 'border-dm-border bg-dm-secondary text-dm-muted hover:text-dm-primary'
                    }`}
                  >
                    {LANG_LABELS[code] ?? code}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="ocr-export" className="mb-1 block text-xs font-medium text-dm-muted">
                Output format
              </label>
              <select
                id="ocr-export"
                value={exportFormat}
                onChange={(e) => setExportFormat(e.target.value as 'txt' | 'docx' | 'pdf')}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
              >
                <option value="pdf">Searchable PDF (.pdf — invisible text layer)</option>
                <option value="txt">Plain Text (.txt)</option>
                <option value="docx">Word Document (.docx)</option>
              </select>
            </div>
            {(docs[0]?.extension === '.pdf' ||
              docs[0]?.extension === '.docx' ||
              docs[0]?.extension === '.doc') && (
              <div>
                <label htmlFor="ocr-range" className="mb-1 block text-xs font-medium text-dm-muted">
                  Pages (optional)
                </label>
                <input
                  id="ocr-range"
                  type="text"
                  value={pageRange}
                  onChange={(e) => setPageRange(e.target.value)}
                  placeholder="e.g., 1-5, 8"
                  className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                />
              </div>
            )}
          </div>

          <div>
            <p className="mb-2 text-xs font-medium text-dm-muted">
              Optional image preprocessing (originals are always preserved):
            </p>
            <div className="flex flex-wrap gap-4 text-xs text-dm-primary">
              {(
                [
                  ['grayscale', 'Grayscale'],
                  ['denoise', 'Noise reduction'],
                  ['contrast', 'Contrast boost'],
                  ['threshold', 'Adaptive threshold'],
                  ['deskew', 'Deskew'],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="inline-flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={prep[key]}
                    onChange={(e) => setPrep((prev) => ({ ...prev, [key]: e.target.checked }))}
                    className="accent-dm-accent"
                  />
                  {label}
                </label>
              ))}
            </div>
          </div>

          <button
            type="button"
            onClick={() => void handleRun()}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft transition hover:opacity-95"
          >
            <ScanText className="h-4 w-4" />
            Run OCR ({selectedLangs.join('+')})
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
        <>
          <ResultsPanel
            job={job}
            onPreview={(url) => setPreviewUrl(url)}
            onReset={resetAll}
            stats={[
              { label: 'Language(s)', value: String(job.metadata.language ?? '') },
              {
                label: 'Confidence',
                value:
                  job.metadata.average_confidence != null
                    ? `${job.metadata.average_confidence}%`
                    : '—',
              },
              { label: 'Pages', value: String(job.metadata.pages_processed ?? 0) },
              { label: 'Words', value: Number(job.metadata.word_count ?? 0).toLocaleString() },
            ]}
          />

          {previewText && (
            <section className="space-y-2 rounded-2xl border border-dm-border bg-dm-card p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-dm-primary">
                  Recognized Text Preview (Editable)
                </h2>
                <button
                  type="button"
                  onClick={() => {
                    void navigator.clipboard.writeText(previewText);
                    notify('Copied OCR text to clipboard.', 'success');
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary"
                >
                  <Copy className="h-3.5 w-3.5" />
                  Copy
                </button>
              </div>
              <textarea
                value={previewText}
                onChange={(e) => setEditedText(e.target.value)}
                rows={10}
                className="w-full rounded-xl border border-dm-border bg-dm-bg p-4 font-mono text-xs text-dm-primary focus:border-dm-accent focus:outline-none"
              />
            </section>
          )}
        </>
      )}

      {previewUrl && <LivePreview url={previewUrl} title="Searchable PDF Preview" />}
    </ToolPageShell>
  );
}
