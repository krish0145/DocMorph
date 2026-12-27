import { useState } from 'react';
import { AlertTriangle, Calendar, Search, Sparkles } from 'lucide-react';
import { UploadZone } from '../upload/UploadZone';
import { ProcessingPanel } from '../processing/ProcessingPanel';
import { ResultsPanel } from '../results/ResultsPanel';
import { LivePreview } from '../preview/LivePreview';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import {
  analyzeSmartDates,
  cancelJob,
  deleteDocument,
  getDocumentPreviewPdfUrl,
  startDateReplace,
} from '../../services/api';
import type { DocumentInfo } from '../../types/api';

interface DetectedDate {
  date_text: string;
  format_key: string;
  iso_guess: string | null;
  ambiguous: boolean;
  count: number;
  pages: number[];
  locations: string[];
}

export function SmartDateReplacePanel({ maxFileBytes }: { maxFileBytes?: number }) {
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [pageRange, setPageRange] = useState('');
  const [scanning, setScanning] = useState(false);
  const [dates, setDates] = useState<DetectedDate[]>([]);
  const [hasScanned, setHasScanned] = useState(false);
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [confirmedAmbiguous, setConfirmedAmbiguous] = useState<Record<string, boolean>>({});
  const [newIsoDate, setNewIsoDate] = useState('');
  const [jobId, setJobId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const resetAll = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(null);
    setDates([]);
    setHasScanned(false);
    setSelected({});
    setConfirmedAmbiguous({});
    setJobId(null);
    setPreviewUrl(null);
    setError(null);
    resetJob();
  };

  const handleScan = async () => {
    if (!doc) return;
    setError(null);
    setScanning(true);
    setJobId(null);
    resetJob();
    try {
      const res = await analyzeSmartDates({
        document_id: doc.document_id,
        page_range: pageRange.trim() || undefined,
      });
      setDates(res.dates);
      setHasScanned(true);
      const initSel: Record<string, boolean> = {};
      res.dates.forEach((d) => {
        initSel[d.date_text] = !d.ambiguous;
      });
      setSelected(initSel);
      setConfirmedAmbiguous({});
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Date detection failed.');
    } finally {
      setScanning(false);
    }
  };

  const handleApply = async () => {
    if (!doc) return;
    if (!newIsoDate) {
      setError('Choose a replacement date first.');
      return;
    }
    const chosen = dates.filter(
      (d) => selected[d.date_text] && (!d.ambiguous || confirmedAmbiguous[d.date_text]),
    );
    if (chosen.length === 0) {
      setError('Select at least one detected date (and confirm any ambiguous dates).');
      return;
    }
    setError(null);
    setPreviewUrl(null);
    try {
      const created = await startDateReplace({
        document_id: doc.document_id,
        replacements: chosen.map((d) => ({ old_date: d.date_text, new_date: newIsoDate })),
        page_range: pageRange.trim() || undefined,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Date replacement failed.');
    }
  };

  return (
    <div className="space-y-6">
      <UploadZone
        accept=".pdf,.docx,.doc"
        formatsLabel="PDF, DOCX, DOC"
        maxSizeBytes={maxFileBytes}
        uploadedDocs={doc ? [doc] : []}
        onUploaded={(docs) => {
          setDoc(docs[0]);
          setDates([]);
          setHasScanned(false);
          setJobId(null);
          setPreviewUrl(null);
          resetJob();
        }}
        onRemove={resetAll}
      />

      {doc && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <div className="flex items-start gap-3">
            <Calendar className="mt-0.5 h-5 w-5 text-dm-accent" />
            <div>
              <h2 className="text-base font-semibold text-dm-primary">Smart Date Replace</h2>
              <p className="text-xs text-dm-muted">
                Automatically detects DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY, YYYY-MM-DD, and textual
                dates, preserving each original format. Ambiguous numeric dates require explicit
                confirmation.
              </p>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-dm-muted">
                New replacement date
              </label>
              <input
                type="date"
                value={newIsoDate}
                onChange={(e) => setNewIsoDate(e.target.value)}
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
              />
            </div>
            {doc.extension === '.pdf' && (
              <div>
                <label className="mb-1 block text-xs font-medium text-dm-muted">
                  Page range (optional)
                </label>
                <input
                  type="text"
                  value={pageRange}
                  onChange={(e) => setPageRange(e.target.value)}
                  placeholder="e.g., 1, 2-4"
                  className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                />
              </div>
            )}
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              disabled={scanning}
              onClick={() => void handleScan()}
              className="inline-flex items-center gap-2 rounded-xl border border-dm-accent bg-dm-accent/15 px-5 py-2.5 text-sm font-semibold text-dm-accent hover:bg-dm-accent hover:text-white"
            >
              <Search className="h-4 w-4" />
              {scanning ? 'Detecting dates…' : 'Detect Dates'}
            </button>
            <button
              type="button"
              disabled={dates.length === 0 || !newIsoDate}
              onClick={() => void handleApply()}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft disabled:opacity-50"
            >
              <Sparkles className="h-4 w-4" />
              Replace Selected Dates
            </button>
          </div>

          {hasScanned && dates.length === 0 && (
            <p className="rounded-xl border border-dm-warning/40 bg-dm-warning/10 p-3 text-xs text-dm-warning">
              No recognizable date patterns were found in this document.
            </p>
          )}

          {dates.length > 0 && (
            <div className="space-y-2">
              {dates.map((d) => (
                <div
                  key={d.date_text}
                  className="flex flex-col gap-2 rounded-xl border border-dm-border bg-dm-secondary/50 p-3 text-xs sm:flex-row sm:items-center sm:justify-between"
                >
                  <label className="flex items-center gap-2.5">
                    <input
                      type="checkbox"
                      checked={Boolean(selected[d.date_text])}
                      onChange={(e) =>
                        setSelected((prev) => ({ ...prev, [d.date_text]: e.target.checked }))
                      }
                      className="accent-dm-accent"
                    />
                    <span className="font-mono font-semibold text-dm-primary">{d.date_text}</span>
                    <span className="rounded bg-dm-bg px-2 py-0.5 text-[11px] text-dm-muted">
                      {d.count}× · {d.locations.slice(0, 2).join(', ')}
                    </span>
                  </label>
                  {d.ambiguous && (
                    <label className="inline-flex items-center gap-1.5 text-dm-warning">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      <input
                        type="checkbox"
                        checked={Boolean(confirmedAmbiguous[d.date_text])}
                        onChange={(e) =>
                          setConfirmedAmbiguous((prev) => ({
                            ...prev,
                            [d.date_text]: e.target.checked,
                          }))
                        }
                        className="accent-dm-warning"
                      />
                      Confirm ambiguous date (DD/MM vs MM/DD)
                    </label>
                  )}
                </div>
              ))}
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
        <ResultsPanel
          job={job}
          onPreview={(url) => setPreviewUrl(url)}
          onReset={resetAll}
          stats={[
            { label: 'Total Matches', value: String(job.metadata.total_matches ?? 0) },
            { label: 'Replaced', value: String(job.metadata.succeeded ?? 0) },
            { label: 'Skipped', value: String(job.metadata.skipped ?? 0) },
          ]}
        />
      )}

      {previewUrl && doc && (
        <LivePreview
          url={getDocumentPreviewPdfUrl(doc.document_id)}
          compareUrl={previewUrl}
          title="Date Replace Comparison"
        />
      )}
    </div>
  );
}
