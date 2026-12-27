import { useState } from 'react';
import { Minimize2 } from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { ProcessingPanel } from '../../components/processing/ProcessingPanel';
import { ResultsPanel } from '../../components/results/ResultsPanel';
import { LivePreview } from '../../components/preview/LivePreview';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import { cancelJob, deleteDocument, formatBytes, startCompress } from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'compress-pdf')!;

export default function CompressDocumentsPage() {
  const status = useBackendStatus();
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [preset, setPreset] = useState<'low' | 'balanced' | 'high' | 'custom'>('balanced');
  const [dpi, setDpi] = useState(150);
  const [quality, setQuality] = useState(72);
  const [stripMeta, setStripMeta] = useState(false);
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

  const handleCompress = async () => {
    if (!doc) return;
    setError(null);
    setPreviewUrl(null);
    try {
      const created = await startCompress({
        document_id: doc.document_id,
        preset,
        image_dpi: dpi,
        image_quality: quality,
        strip_metadata: stripMeta,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Compression failed.');
    }
  };

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <UploadZone
        accept=".pdf,.docx,.doc,.png,.jpg,.jpeg,.webp"
        formatsLabel="PDF, DOCX, DOC, PNG, JPG, WEBP"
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

      {doc && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <div>
            <h2 className="text-base font-semibold text-dm-primary">Compression Settings</h2>
            <p className="text-xs text-dm-muted">
              Uses local PyMuPDF + Pillow optimization (no Ghostscript). Originals are preserved if
              compression cannot shrink the file.
            </p>
          </div>

          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {(
              [
                ['low', 'Low', 'Prioritize quality'],
                ['balanced', 'Balanced', 'Recommended'],
                ['high', 'High', 'Smallest size'],
                ['custom', 'Custom', 'Tune DPI & quality'],
              ] as const
            ).map(([id, title, sub]) => (
              <button
                key={id}
                type="button"
                onClick={() => setPreset(id)}
                className={`rounded-xl border p-3.5 text-left transition ${
                  preset === id
                    ? 'border-dm-accent bg-dm-accent/10'
                    : 'border-dm-border bg-dm-secondary/50 hover:border-dm-accent/40'
                }`}
              >
                <p className="text-sm font-semibold text-dm-primary">{title}</p>
                <p className="text-xs text-dm-muted">{sub}</p>
              </button>
            ))}
          </div>

          {preset === 'custom' && (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-dm-muted">
                  Target image DPI: {dpi}
                </label>
                <input
                  type="range"
                  min={50}
                  max={300}
                  value={dpi}
                  onChange={(e) => setDpi(Number(e.target.value))}
                  className="w-full accent-dm-accent"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-dm-muted">
                  JPEG quality: {quality}%
                </label>
                <input
                  type="range"
                  min={30}
                  max={95}
                  value={quality}
                  onChange={(e) => setQuality(Number(e.target.value))}
                  className="w-full accent-dm-accent"
                />
              </div>
            </div>
          )}

          {doc.extension === '.pdf' && (
            <label className="inline-flex items-center gap-2 text-sm text-dm-primary">
              <input
                type="checkbox"
                checked={stripMeta}
                onChange={(e) => setStripMeta(e.target.checked)}
                className="accent-dm-accent"
              />
              Remove optional PDF metadata
            </label>
          )}

          <div>
            <button
              type="button"
              onClick={() => void handleCompress()}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft transition hover:opacity-95"
            >
              <Minimize2 className="h-4 w-4" />
              Compress Document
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
            { label: 'Original Size', value: formatBytes(Number(job.metadata.original_size_bytes ?? 0)) },
            { label: 'Compressed Size', value: formatBytes(Number(job.metadata.output_size_bytes ?? 0)) },
            { label: 'Saved', value: `${job.metadata.saved_percent ?? 0}%` },
            { label: 'Images Optimized', value: String(job.metadata.images_recompressed ?? 0) },
          ]}
        />
      )}

      {previewUrl && <LivePreview url={previewUrl} title="Compressed PDF Preview" />}
    </ToolPageShell>
  );
}
