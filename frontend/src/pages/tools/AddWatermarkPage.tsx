import { useState } from 'react';
import { Stamp } from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { ProcessingPanel } from '../../components/processing/ProcessingPanel';
import { ResultsPanel } from '../../components/results/ResultsPanel';
import { LivePreview } from '../../components/preview/LivePreview';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import {
  cancelJob,
  deleteDocument,
  getDocumentPreviewPdfUrl,
  startAddWatermark,
} from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'add-watermark')!;

export default function AddWatermarkPage() {
  const status = useBackendStatus();
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [wmImg, setWmImg] = useState<DocumentInfo | null>(null);
  const [kind, setKind] = useState<'text' | 'image'>('text');
  const [text, setText] = useState('CONFIDENTIAL');
  const [fontSize, setFontSize] = useState(42);
  const [colorHex, setColorHex] = useState('#6366F1');
  const [opacity, setOpacity] = useState(0.25);
  const [rotation, setRotation] = useState(35);
  const [position, setPosition] = useState<
    'center' | 'tiled' | 'top_left' | 'top_right' | 'bottom_left' | 'bottom_right'
  >('center');
  const [imgScale, setImgScale] = useState(35);
  const [pageTarget, setPageTarget] = useState<'all' | 'odd' | 'even' | 'range'>('all');
  const [pageRange, setPageRange] = useState('');
  const [jobId, setJobId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const resetAll = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    if (wmImg) void deleteDocument(wmImg.document_id).catch(() => undefined);
    setDoc(null);
    setWmImg(null);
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
      const created = await startAddWatermark({
        document_id: doc.document_id,
        kind,
        text,
        font_size: fontSize,
        color_hex: colorHex,
        opacity,
        rotation,
        position,
        watermark_document_id: kind === 'image' ? wmImg?.document_id : undefined,
        image_scale_pct: imgScale,
        page_target: pageTarget,
        page_range: pageTarget === 'range' ? pageRange.trim() : undefined,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Watermark failed.');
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
          resetJob();
        }}
        onRemove={resetAll}
      />

      {doc && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setKind('text')}
              className={`rounded-lg border px-4 py-2 text-xs font-semibold ${
                kind === 'text'
                  ? 'border-dm-accent bg-dm-accent text-white'
                  : 'border-dm-border bg-dm-secondary text-dm-muted'
              }`}
            >
              Text Watermark
            </button>
            <button
              type="button"
              onClick={() => setKind('image')}
              className={`rounded-lg border px-4 py-2 text-xs font-semibold ${
                kind === 'image'
                  ? 'border-dm-accent bg-dm-accent text-white'
                  : 'border-dm-border bg-dm-secondary text-dm-muted'
              }`}
            >
              Image Watermark (PNG / JPG)
            </button>
          </div>

          {kind === 'text' ? (
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium text-dm-muted">Watermark text</label>
                <input
                  type="text"
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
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
              <div>
                <label className="mb-1 block text-xs font-medium text-dm-muted">
                  Font size: {fontSize}pt
                </label>
                <input
                  type="range"
                  min={12}
                  max={120}
                  value={fontSize}
                  onChange={(e) => setFontSize(Number(e.target.value))}
                  className="w-full accent-dm-accent"
                />
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              <UploadZone
                accept=".png,.jpg,.jpeg"
                formatsLabel="PNG, JPG"
                uploadedDocs={wmImg ? [wmImg] : []}
                onUploaded={(docs) => setWmImg(docs[0])}
                onRemove={() => setWmImg(null)}
              />
              <div className="max-w-xs">
                <label className="mb-1 block text-xs font-medium text-dm-muted">
                  Image width: {imgScale}% of page
                </label>
                <input
                  type="range"
                  min={10}
                  max={85}
                  value={imgScale}
                  onChange={(e) => setImgScale(Number(e.target.value))}
                  className="w-full accent-dm-accent"
                />
              </div>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">
                Opacity: {Math.round(opacity * 100)}%
              </label>
              <input
                type="range"
                min={0.05}
                max={1}
                step={0.05}
                value={opacity}
                onChange={(e) => setOpacity(Number(e.target.value))}
                className="w-full accent-dm-accent"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">
                Rotation: {rotation}°
              </label>
              <input
                type="range"
                min={-90}
                max={90}
                value={rotation}
                onChange={(e) => setRotation(Number(e.target.value))}
                className="w-full accent-dm-accent"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">Position</label>
              <select
                value={position}
                onChange={(e) => setPosition(e.target.value as typeof position)}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
              >
                <option value="center">Center</option>
                <option value="tiled">Tiled grid</option>
                <option value="top_left">Top Left</option>
                <option value="top_right">Top Right</option>
                <option value="bottom_left">Bottom Left</option>
                <option value="bottom_right">Bottom Right</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">Pages</label>
              <select
                value={pageTarget}
                onChange={(e) => setPageTarget(e.target.value as typeof pageTarget)}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
              >
                <option value="all">All pages</option>
                <option value="odd">Odd pages</option>
                <option value="even">Even pages</option>
                <option value="range">Custom range</option>
              </select>
            </div>
          </div>

          {pageTarget === 'range' && (
            <input
              type="text"
              value={pageRange}
              onChange={(e) => setPageRange(e.target.value)}
              placeholder="e.g., 1, 3-5"
              className="max-w-xs rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
            />
          )}

          <div>
            <button
              type="button"
              disabled={kind === 'image' && !wmImg}
              onClick={() => void handleApply()}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft disabled:opacity-50"
            >
              <Stamp className="h-4 w-4" />
              Apply Watermark
            </button>
          </div>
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
            { label: 'Type', value: String(job.metadata.kind ?? kind).toUpperCase() },
            { label: 'Pages Watermarked', value: String(job.metadata.pages_watermarked ?? 0) },
            { label: 'Position', value: String(job.metadata.position ?? position) },
          ]}
        />
      )}

      {doc && (
        <LivePreview
          url={previewUrl ?? getDocumentPreviewPdfUrl(doc.document_id)}
          title="Watermark Preview"
        />
      )}
    </ToolPageShell>
  );
}
