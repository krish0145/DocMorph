import { useState } from 'react';
import { AlertTriangle, ScanText, ShieldAlert, Sparkles } from 'lucide-react';
import { UploadZone } from '../upload/UploadZone';
import { ProcessingPanel } from '../processing/ProcessingPanel';
import { ResultsPanel } from '../results/ResultsPanel';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import {
  cancelJob,
  deleteDocument,
  detectImageOcrRegions,
  getDocumentFileUrl,
  getJobDownloadUrl,
  startImageOcrEdit,
} from '../../services/api';
import type { DocumentInfo } from '../../types/api';

interface OcrRegion {
  region_id: string;
  text: string;
  x: number;
  y: number;
  w: number;
  h: number;
  confidence: number;
  low_confidence: boolean;
}

export function ImageOcrEditPanel({ maxFileBytes }: { maxFileBytes?: number }) {
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [authorizedAck, setAuthorizedAck] = useState(false);
  const [detecting, setDetecting] = useState(false);
  const [imgSize, setImgSize] = useState({ w: 1, h: 1 });
  const [regions, setRegions] = useState<OcrRegion[]>([]);
  const [edits, setEdits] = useState<Record<string, { enabled: boolean; text: string }>>({});
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const resetAll = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(null);
    setRegions([]);
    setEdits({});
    setAuthorizedAck(false);
    setJobId(null);
    setError(null);
    resetJob();
  };

  const handleDetect = async () => {
    if (!doc) return;
    setError(null);
    setDetecting(true);
    setJobId(null);
    resetJob();
    try {
      const res = await detectImageOcrRegions({ document_id: doc.document_id, language: 'eng' });
      setImgSize({ w: res.image_width, h: res.image_height });
      setRegions(res.regions);
      const init: Record<string, { enabled: boolean; text: string }> = {};
      res.regions.forEach((r) => {
        init[r.region_id] = { enabled: false, text: r.text };
      });
      setEdits(init);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'OCR region detection failed.');
    } finally {
      setDetecting(false);
    }
  };

  const handleApply = async () => {
    if (!doc) return;
    if (!authorizedAck) {
      setError('Confirm you are authorized to edit this image before applying changes.');
      return;
    }
    const chosen = regions
      .filter((r) => edits[r.region_id]?.enabled)
      .map((r) => ({
        x: r.x,
        y: r.y,
        w: r.w,
        h: r.h,
        replacement_text: edits[r.region_id].text,
      }));
    if (chosen.length === 0) {
      setError('Check and approve at least one text region to edit.');
      return;
    }
    setError(null);
    try {
      const created = await startImageOcrEdit({
        document_id: doc.document_id,
        edits: chosen,
        acknowledged_authorized_use: true,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to apply image text edits.');
    }
  };

  const origUrl = doc ? getDocumentFileUrl(doc.document_id) : '';
  const afterUrl =
    job && job.status === 'completed' ? getJobDownloadUrl(job.job_id, undefined, true) : '';

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-dm-warning/40 bg-dm-warning/10 p-4 text-xs text-dm-primary">
        <div className="flex items-start gap-2.5">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-dm-warning" />
          <div className="space-y-1">
            <p className="font-semibold text-dm-warning">Authorized Use Only &amp; Fidelity Notice</p>
            <p className="text-dm-muted">
              Intended strictly for user-owned images and reusable templates. Do NOT use this tool
              to falsify academic submissions, identity documents, certificates, or official
              records. Font, color, and background reconstruction are approximate — never
              pixel-perfect.
            </p>
          </div>
        </div>
      </div>

      <UploadZone
        accept=".png,.jpg,.jpeg,.webp,.tif,.tiff"
        formatsLabel="PNG, JPG, JPEG, WEBP, TIFF"
        maxSizeBytes={maxFileBytes}
        uploadedDocs={doc ? [doc] : []}
        onUploaded={(docs) => {
          setDoc(docs[0]);
          setRegions([]);
          setEdits({});
          setJobId(null);
          setError(null);
          resetJob();
        }}
        onRemove={resetAll}
      />

      {doc && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <label className="flex items-start gap-2.5 text-sm text-dm-primary">
            <input
              type="checkbox"
              checked={authorizedAck}
              onChange={(e) => setAuthorizedAck(e.target.checked)}
              className="mt-1 accent-dm-accent"
            />
            <span>
              I confirm this image is owned by me or I am authorized to edit it, and I will not
              falsify academic, identity, or official records.
            </span>
          </label>

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              disabled={detecting}
              onClick={() => void handleDetect()}
              className="inline-flex items-center gap-2 rounded-xl border border-dm-accent bg-dm-accent/15 px-5 py-2.5 text-sm font-semibold text-dm-accent hover:bg-dm-accent hover:text-white"
            >
              <ScanText className="h-4 w-4" />
              {detecting ? 'Detecting regions…' : 'Detect OCR Text Regions'}
            </button>
            <button
              type="button"
              disabled={!authorizedAck || regions.length === 0}
              onClick={() => void handleApply()}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft disabled:opacity-50"
            >
              <Sparkles className="h-4 w-4" />
              Apply Approved Edits
            </button>
          </div>

          {regions.length > 0 && (
            <div className="grid gap-5 lg:grid-cols-2">
              <div className="overflow-hidden rounded-xl border border-dm-border bg-dm-bg p-2">
                <p className="mb-2 text-xs font-medium text-dm-muted">
                  Detected Bounding Boxes (Amber = low confidence &lt; 75%)
                </p>
                <div className="relative">
                  <img src={origUrl} alt="Original with OCR boxes" className="block w-full rounded" />
                  <svg
                    viewBox={`0 0 ${imgSize.w} ${imgSize.h}`}
                    className="pointer-events-none absolute inset-0 h-full w-full"
                  >
                    {regions.map((r) => (
                      <rect
                        key={r.region_id}
                        x={r.x}
                        y={r.y}
                        width={r.w}
                        height={r.h}
                        fill="none"
                        stroke={r.low_confidence ? '#F59E0B' : '#22C55E'}
                        strokeWidth={Math.max(2, Math.round(imgSize.w / 320))}
                      />
                    ))}
                  </svg>
                </div>
              </div>

              <div className="max-h-96 space-y-2 overflow-y-auto pr-1">
                {regions.map((r) => {
                  const st = edits[r.region_id] ?? { enabled: false, text: r.text };
                  return (
                    <div
                      key={r.region_id}
                      className="space-y-1.5 rounded-xl border border-dm-border bg-dm-secondary/50 p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <label className="inline-flex items-center gap-2 font-medium text-dm-primary">
                          <input
                            type="checkbox"
                            checked={st.enabled}
                            onChange={(e) =>
                              setEdits((prev) => ({
                                ...prev,
                                [r.region_id]: { ...st, enabled: e.target.checked },
                              }))
                            }
                            className="accent-dm-accent"
                          />
                          <span>Approve edit: “{r.text}”</span>
                        </label>
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono text-[10px] ${
                            r.low_confidence
                              ? 'bg-dm-warning/15 text-dm-warning'
                              : 'bg-dm-success/15 text-dm-success'
                          }`}
                        >
                          {r.low_confidence && <AlertTriangle className="h-3 w-3" />}
                          {r.confidence}%
                        </span>
                      </div>
                      {st.enabled && (
                        <input
                          type="text"
                          value={st.text}
                          onChange={(e) =>
                            setEdits((prev) => ({
                              ...prev,
                              [r.region_id]: { ...st, text: e.target.value },
                            }))
                          }
                          className="w-full rounded-lg border border-dm-border bg-dm-bg px-2.5 py-1.5 text-xs text-dm-primary"
                        />
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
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
              { label: 'Regions Edited', value: String(job.metadata.regions_edited ?? 0) },
              { label: 'Original Preserved', value: 'Yes' },
              { label: 'Matching', value: 'Approximate' },
            ]}
          />
          {afterUrl && (
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-2xl border border-dm-border bg-dm-card p-3">
                <p className="mb-2 text-xs font-semibold text-dm-muted">Before (Original)</p>
                <img src={origUrl} alt="Before edit" className="w-full rounded-lg" />
              </div>
              <div className="rounded-2xl border border-dm-accent/40 bg-dm-card p-3">
                <p className="mb-2 text-xs font-semibold text-dm-accent">After (Edited Copy)</p>
                <img src={afterUrl} alt="After edit" className="w-full rounded-lg" />
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
