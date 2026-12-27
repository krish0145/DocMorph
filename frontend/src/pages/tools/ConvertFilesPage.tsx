import { useMemo, useState } from 'react';
import { ArrowDown, ArrowLeftRight, ArrowUp, Info, Trash2 } from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { ProcessingPanel } from '../../components/processing/ProcessingPanel';
import { ResultsPanel } from '../../components/results/ResultsPanel';
import { LivePreview } from '../../components/preview/LivePreview';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import { cancelJob, deleteDocument, formatBytes, startConvertFiles } from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'convert-files')!;
const IMAGE_EXTS = new Set(['.png', '.jpg', '.jpeg', '.webp', '.tif', '.tiff']);

const OUTPUT_OPTIONS: Record<string, Array<{ ext: string; label: string; mode: 'native' | 'converted' }>> = {
  '.pdf': [
    { ext: 'docx', label: 'Word (.docx) — pdf2docx', mode: 'converted' },
    { ext: 'txt', label: 'Plain Text (.txt)', mode: 'native' },
    { ext: 'md', label: 'Markdown (.md)', mode: 'native' },
    { ext: 'png', label: 'PNG Image(s)', mode: 'native' },
    { ext: 'jpg', label: 'JPG Image(s)', mode: 'native' },
  ],
  '.docx': [
    { ext: 'pdf', label: 'PDF (.pdf) — LibreOffice', mode: 'converted' },
    { ext: 'txt', label: 'Plain Text (.txt)', mode: 'native' },
    { ext: 'md', label: 'Markdown (.md)', mode: 'native' },
  ],
  '.doc': [
    { ext: 'pdf', label: 'PDF (.pdf) — LibreOffice', mode: 'converted' },
    { ext: 'docx', label: 'Word (.docx) — LibreOffice', mode: 'converted' },
    { ext: 'txt', label: 'Plain Text (.txt) — LibreOffice', mode: 'converted' },
  ],
  '.txt': [
    { ext: 'pdf', label: 'PDF (.pdf)', mode: 'converted' },
    { ext: 'docx', label: 'Word (.docx)', mode: 'native' },
    { ext: 'md', label: 'Markdown (.md)', mode: 'native' },
  ],
  '.md': [
    { ext: 'pdf', label: 'PDF (.pdf)', mode: 'converted' },
    { ext: 'docx', label: 'Word (.docx)', mode: 'native' },
    { ext: 'txt', label: 'Plain Text (.txt)', mode: 'native' },
  ],
  '.png': [
    { ext: 'pdf', label: 'PDF (.pdf)', mode: 'native' },
    { ext: 'jpg', label: 'JPG (.jpg)', mode: 'native' },
    { ext: 'webp', label: 'WEBP (.webp)', mode: 'native' },
  ],
  '.jpg': [
    { ext: 'pdf', label: 'PDF (.pdf)', mode: 'native' },
    { ext: 'png', label: 'PNG (.png)', mode: 'native' },
    { ext: 'webp', label: 'WEBP (.webp)', mode: 'native' },
  ],
  '.jpeg': [
    { ext: 'pdf', label: 'PDF (.pdf)', mode: 'native' },
    { ext: 'png', label: 'PNG (.png)', mode: 'native' },
    { ext: 'webp', label: 'WEBP (.webp)', mode: 'native' },
  ],
  '.webp': [
    { ext: 'pdf', label: 'PDF (.pdf)', mode: 'native' },
    { ext: 'png', label: 'PNG (.png)', mode: 'native' },
    { ext: 'jpg', label: 'JPG (.jpg)', mode: 'native' },
  ],
  '.tif': [
    { ext: 'pdf', label: 'PDF (.pdf)', mode: 'native' },
    { ext: 'png', label: 'PNG (.png)', mode: 'native' },
    { ext: 'jpg', label: 'JPG (.jpg)', mode: 'native' },
  ],
  '.tiff': [
    { ext: 'pdf', label: 'PDF (.pdf)', mode: 'native' },
    { ext: 'png', label: 'PNG (.png)', mode: 'native' },
    { ext: 'jpg', label: 'JPG (.jpg)', mode: 'native' },
  ],
};

export default function ConvertFilesPage() {
  const status = useBackendStatus();
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [target, setTarget] = useState('pdf');
  const [dpi, setDpi] = useState(150);
  const [pageRange, setPageRange] = useState('');
  const [pageSize, setPageSize] = useState<'a4' | 'letter' | 'original'>('a4');
  const [orientation, setOrientation] = useState<'portrait' | 'landscape'>('portrait');
  const [marginMm, setMarginMm] = useState(10);
  const [fitToPage, setFitToPage] = useState(true);
  const [quality, setQuality] = useState(85);
  const [bgColor, setBgColor] = useState('#FFFFFF');
  const [jobId, setJobId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const hasLibreOffice = Boolean(status.capabilities?.dependencies.external.libreoffice?.available);

  const availableTargets = useMemo(() => {
    if (docs.length === 0) return [];
    const allImages = docs.every((d) => IMAGE_EXTS.has(d.extension));
    if (docs.length > 1 && allImages) {
      return [{ ext: 'pdf', label: 'Single PDF (.pdf) from images', mode: 'native' as const }];
    }
    return OUTPUT_OPTIONS[docs[0].extension] ?? [];
  }, [docs]);

  const effectiveTarget = availableTargets.some((o) => o.ext === target)
    ? target
    : (availableTargets[0]?.ext ?? 'pdf');
  const selectedOpt = availableTargets.find((o) => o.ext === effectiveTarget);
  const isImageToPdf =
    docs.length > 0 && docs.every((d) => IMAGE_EXTS.has(d.extension)) && effectiveTarget === 'pdf';
  const isPdfToImage =
    docs.length === 1 && docs[0].extension === '.pdf' && (effectiveTarget === 'png' || effectiveTarget === 'jpg');

  const move = (idx: number, delta: -1 | 1) => {
    setDocs((prev) => {
      const nextIdx = idx + delta;
      if (nextIdx < 0 || nextIdx >= prev.length) return prev;
      const copy = [...prev];
      [copy[idx], copy[nextIdx]] = [copy[nextIdx], copy[idx]];
      return copy;
    });
  };

  const resetAll = () => {
    docs.forEach((d) => void deleteDocument(d.document_id).catch(() => undefined));
    setDocs([]);
    setJobId(null);
    setPreviewUrl(null);
    setError(null);
    resetJob();
  };

  const handleConvert = async () => {
    if (docs.length === 0) return;
    setError(null);
    setPreviewUrl(null);
    try {
      const created = await startConvertFiles({
        document_ids: docs.map((d) => d.document_id),
        target_format: effectiveTarget,
        page_range: pageRange.trim() || undefined,
        dpi,
        page_size: pageSize,
        orientation,
        margin_mm: marginMm,
        fit_to_page: fitToPage,
        quality,
        background_color: bgColor,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Conversion failed to start.');
    }
  };

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <UploadZone
        accept=".pdf,.docx,.doc,.txt,.md,.png,.jpg,.jpeg,.webp,.tif,.tiff"
        formatsLabel="PDF, DOCX, DOC, TXT, MD, PNG, JPG, WEBP, TIFF"
        multiple
        maxSizeBytes={status.capabilities?.limits.max_file_size_bytes}
        uploadedDocs={docs}
        onUploaded={(added) => {
          setError(null);
          setJobId(null);
          setPreviewUrl(null);
          resetJob();
          setDocs((prev) => {
            const allImg = [...prev, ...added].every((d) => IMAGE_EXTS.has(d.extension));
            return allImg ? [...prev, ...added].slice(0, 50) : [added[0]];
          });
        }}
      />

      {!hasLibreOffice && (
        <div className="rounded-xl border border-dm-warning/40 bg-dm-warning/10 p-3.5 text-xs text-dm-warning">
          LibreOffice is not detected on this system. Office conversions (DOCX→PDF, DOC→PDF/DOCX)
          require LibreOffice.
        </div>
      )}

      {docs.length > 0 && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-dm-primary">Conversion Settings</h2>
              <p className="text-xs text-dm-muted">
                {docs.length === 1
                  ? `${docs[0].filename} (${formatBytes(docs[0].size_bytes)})`
                  : `${docs.length} images selected for PDF bundling`}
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

          {docs.length > 1 && (
            <ul className="space-y-2">
              {docs.map((item, idx) => (
                <li
                  key={item.document_id}
                  className="flex items-center justify-between rounded-xl border border-dm-border bg-dm-secondary/50 px-3 py-2 text-xs"
                >
                  <span className="truncate font-medium text-dm-primary">
                    {idx + 1}. {item.filename} ({formatBytes(item.size_bytes)})
                  </span>
                  <div className="flex gap-1">
                    <button
                      type="button"
                      onClick={() => move(idx, -1)}
                      disabled={idx === 0}
                      className="rounded border border-dm-border bg-dm-card p-1 disabled:opacity-40"
                    >
                      <ArrowUp className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => move(idx, 1)}
                      disabled={idx === docs.length - 1}
                      className="rounded border border-dm-border bg-dm-card p-1 disabled:opacity-40"
                    >
                      <ArrowDown className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        void deleteDocument(item.document_id).catch(() => undefined);
                        setDocs((prev) => prev.filter((d) => d.document_id !== item.document_id));
                      }}
                      className="rounded border border-dm-border bg-dm-card p-1 hover:text-dm-error"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label htmlFor="cv-target" className="mb-1 block text-xs font-medium text-dm-muted">
                Output format
              </label>
              <select
                id="cv-target"
                value={effectiveTarget}
                onChange={(e) => setTarget(e.target.value)}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary focus:border-dm-accent focus:outline-none"
              >
                {availableTargets.map((opt) => (
                  <option key={opt.ext} value={opt.ext}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            {selectedOpt && (
              <div className="flex items-end pb-1">
                <span
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${
                    selectedOpt.mode === 'native'
                      ? 'border-dm-success/35 bg-dm-success/10 text-dm-success'
                      : 'border-dm-accent/35 bg-dm-accent/10 text-dm-accent'
                  }`}
                >
                  <Info className="h-3.5 w-3.5" />
                  {selectedOpt.mode === 'native' ? 'Native Processing' : 'Engine Conversion'}
                </span>
              </div>
            )}

            {isPdfToImage && (
              <>
                <div>
                  <label htmlFor="cv-dpi" className="mb-1 block text-xs font-medium text-dm-muted">
                    Resolution (DPI)
                  </label>
                  <select
                    id="cv-dpi"
                    value={dpi}
                    onChange={(e) => setDpi(Number(e.target.value))}
                    className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                  >
                    <option value={72}>72 DPI (Screen)</option>
                    <option value={150}>150 DPI (Balanced)</option>
                    <option value={300}>300 DPI (Print Quality)</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="cv-range" className="mb-1 block text-xs font-medium text-dm-muted">
                    Page range (optional)
                  </label>
                  <input
                    id="cv-range"
                    type="text"
                    value={pageRange}
                    onChange={(e) => setPageRange(e.target.value)}
                    placeholder="e.g., 1-3, 5"
                    className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                  />
                </div>
              </>
            )}

            {isImageToPdf && (
              <>
                <div>
                  <label className="mb-1 block text-xs font-medium text-dm-muted">Page size</label>
                  <select
                    value={pageSize}
                    onChange={(e) => setPageSize(e.target.value as 'a4' | 'letter' | 'original')}
                    className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                  >
                    <option value="a4">A4</option>
                    <option value="letter">US Letter</option>
                    <option value="original">Original Image Size</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-dm-muted">Orientation</label>
                  <select
                    value={orientation}
                    onChange={(e) => setOrientation(e.target.value as 'portrait' | 'landscape')}
                    className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                  >
                    <option value="portrait">Portrait</option>
                    <option value="landscape">Landscape</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-dm-muted">
                    Margin (mm): {marginMm}
                  </label>
                  <input
                    type="range"
                    min={0}
                    max={30}
                    value={marginMm}
                    onChange={(e) => setMarginMm(Number(e.target.value))}
                    className="w-full accent-dm-accent"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-dm-muted">
                    JPEG Quality: {quality}%
                  </label>
                  <input
                    type="range"
                    min={40}
                    max={100}
                    value={quality}
                    onChange={(e) => setQuality(Number(e.target.value))}
                    className="w-full accent-dm-accent"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-dm-muted">Background</label>
                  <input
                    type="color"
                    value={bgColor}
                    onChange={(e) => setBgColor(e.target.value)}
                    className="h-9 w-20 rounded border border-dm-border bg-dm-bg p-0.5"
                  />
                </div>
                <label className="flex items-center gap-2 self-end pb-2 text-sm text-dm-primary">
                  <input
                    type="checkbox"
                    checked={fitToPage}
                    onChange={(e) => setFitToPage(e.target.checked)}
                    className="accent-dm-accent"
                  />
                  Fit image to page (preserve aspect ratio)
                </label>
              </>
            )}
          </div>

          <p className="text-[11px] text-dm-muted">
            Note: Scanned PDF → Searchable PDF conversion is scheduled for Phase 3C (OCR Scanner).
          </p>

          <button
            type="button"
            onClick={() => void handleConvert()}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft transition hover:opacity-95"
          >
            <ArrowLeftRight className="h-4 w-4" />
            Convert to .{effectiveTarget.toUpperCase()}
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
            { label: 'Input Format', value: String(job.metadata.source_format ?? '').toUpperCase() },
            { label: 'Output Format', value: String(job.metadata.target_format ?? '').toUpperCase() },
            { label: 'Input Size', value: formatBytes(Number(job.metadata.original_size_bytes ?? 0)) },
            { label: 'Output Size', value: formatBytes(Number(job.metadata.output_size_bytes ?? 0)) },
          ]}
        />
      )}

      {previewUrl && <LivePreview url={previewUrl} title="Converted Output Preview" />}
    </ToolPageShell>
  );
}
