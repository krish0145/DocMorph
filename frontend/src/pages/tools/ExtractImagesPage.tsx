import { useState } from 'react';
import { Images } from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { ProcessingPanel } from '../../components/processing/ProcessingPanel';
import { ResultsPanel } from '../../components/results/ResultsPanel';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import { cancelJob, deleteDocument, formatBytes, startExtractImages } from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'extract-images')!;

export default function ExtractImagesPage() {
  const status = useBackendStatus();
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [pageRange, setPageRange] = useState('');
  const [minDim, setMinDim] = useState(32);
  const [dedupe, setDedupe] = useState(true);
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const resetAll = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(null);
    setJobId(null);
    setError(null);
    resetJob();
  };

  const handleExtract = async () => {
    if (!doc) return;
    setError(null);
    try {
      const created = await startExtractImages({
        document_id: doc.document_id,
        page_range: pageRange.trim() || undefined,
        min_dimension: minDim,
        deduplicate: dedupe,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Image extraction failed.');
    }
  };

  const extractedList = Array.isArray(job?.metadata.images)
    ? (job.metadata.images as Array<{
        filename: string;
        source_page: number;
        width: number;
        height: number;
        format: string;
        size_bytes: number;
      }>)
    : [];

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <UploadZone
        accept=".pdf,.docx,.doc"
        formatsLabel="PDF, DOCX, DOC"
        maxSizeBytes={status.capabilities?.limits.max_file_size_bytes}
        uploadedDocs={doc ? [doc] : []}
        onUploaded={(docs) => {
          setDoc(docs[0]);
          setJobId(null);
          setError(null);
          resetJob();
        }}
        onRemove={resetAll}
      />

      {doc && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <h2 className="text-base font-semibold text-dm-primary">Extraction Settings</h2>
          <div className="grid gap-4 sm:grid-cols-3">
            {doc.extension === '.pdf' && (
              <div>
                <label className="mb-1 block text-xs font-medium text-dm-muted">
                  Page range (optional)
                </label>
                <input
                  type="text"
                  value={pageRange}
                  onChange={(e) => setPageRange(e.target.value)}
                  placeholder="e.g., 1-5"
                  className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                />
              </div>
            )}
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">
                Min image size (px): {minDim}
              </label>
              <input
                type="number"
                min={0}
                max={2000}
                value={minDim}
                onChange={(e) => setMinDim(Math.max(0, Number(e.target.value) || 0))}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
              />
            </div>
            <label className="flex items-center gap-2 self-end pb-2 text-sm text-dm-primary">
              <input
                type="checkbox"
                checked={dedupe}
                onChange={(e) => setDedupe(e.target.checked)}
                className="accent-dm-accent"
              />
              Deduplicate identical images (SHA-256)
            </label>
          </div>
          <button
            type="button"
            onClick={() => void handleExtract()}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft"
          >
            <Images className="h-4 w-4" />
            Extract Images to ZIP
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
            onReset={resetAll}
            stats={[
              { label: 'Images Extracted', value: String(job.metadata.images_count ?? 0) },
              { label: 'Duplicates Skipped', value: String(job.metadata.duplicates_skipped ?? 0) },
              { label: 'ZIP Size', value: formatBytes(Number(job.metadata.output_size_bytes ?? 0)) },
            ]}
          />
          {extractedList.length > 0 && (
            <section className="rounded-2xl border border-dm-border bg-dm-card p-5">
              <h2 className="mb-3 text-sm font-semibold text-dm-primary">Extracted Image Manifest</h2>
              <div className="max-h-72 overflow-y-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-dm-border text-dm-muted">
                    <tr>
                      <th className="py-2 pr-3">Filename</th>
                      <th className="py-2 pr-3">Page</th>
                      <th className="py-2 pr-3">Dimensions</th>
                      <th className="py-2 pr-3">Format</th>
                      <th className="py-2">Size</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-dm-border/60 font-mono text-dm-primary">
                    {extractedList.map((img) => (
                      <tr key={img.filename}>
                        <td className="py-2 pr-3">{img.filename}</td>
                        <td className="py-2 pr-3">{img.source_page}</td>
                        <td className="py-2 pr-3">
                          {img.width}×{img.height}
                        </td>
                        <td className="py-2 pr-3">{img.format}</td>
                        <td className="py-2">{formatBytes(img.size_bytes)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </ToolPageShell>
  );
}
