import { useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Copy,
  FilePlus,
  LayoutGrid,
  Redo2,
  RotateCw,
  Trash2,
  Undo2,
} from 'lucide-react';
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
  getDocumentThumbnailUrl,
  startOrganize,
} from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'organize-pdf')!;

interface PageItem {
  key: string;
  source_page: number | null;
  rotation: number;
}

export default function OrganizeDocumentsPage() {
  const status = useBackendStatus();
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [pages, setPages] = useState<PageItem[]>([]);
  const [history, setHistory] = useState<PageItem[][]>([]);
  const [future, setFuture] = useState<PageItem[][]>([]);
  const [loadingCount, setLoadingCount] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const commitPages = (next: PageItem[]) => {
    setHistory((h) => [...h.slice(-19), pages]);
    setFuture([]);
    setPages(next);
  };

  const initFromDoc = async (uploaded: DocumentInfo) => {
    setDoc(uploaded);
    setHistory([]);
    setFuture([]);
    setJobId(null);
    setPreviewUrl(null);
    setError(null);
    resetJob();

    let count = uploaded.page_count;
    if (count <= 0 && (uploaded.extension === '.docx' || uploaded.extension === '.doc')) {
      setLoadingCount(true);
      try {
        const res = await fetch(
          `/api/v1/documents/${encodeURIComponent(uploaded.document_id)}/preview-pdf`,
          { credentials: 'include' },
        );
        count = Number(res.headers.get('X-DocMorph-Page-Count') ?? '0');
      } catch {
        setError('Could not render Word pages via LibreOffice.');
      } finally {
        setLoadingCount(false);
      }
    }
    const list: PageItem[] = Array.from({ length: Math.max(0, count) }, (_, i) => ({
      key: `p-${i + 1}-${Date.now()}`,
      source_page: i + 1,
      rotation: 0,
    }));
    setPages(list);
  };

  const move = (idx: number, delta: -1 | 1) => {
    const target = idx + delta;
    if (target < 0 || target >= pages.length) return;
    const copy = [...pages];
    [copy[idx], copy[target]] = [copy[target], copy[idx]];
    commitPages(copy);
  };

  const rotate = (idx: number) => {
    commitPages(
      pages.map((p, i) => (i === idx ? { ...p, rotation: (p.rotation + 90) % 360 } : p)),
    );
  };

  const duplicate = (idx: number) => {
    const item = pages[idx];
    const copy = [...pages];
    copy.splice(idx + 1, 0, { ...item, key: `dup-${Date.now()}-${Math.random()}` });
    commitPages(copy);
  };

  const remove = (idx: number) => {
    if (pages.length <= 1) return;
    commitPages(pages.filter((_, i) => i !== idx));
  };

  const addBlank = () => {
    commitPages([...pages, { key: `blank-${Date.now()}`, source_page: null, rotation: 0 }]);
  };

  const reverseAll = () => commitPages([...pages].reverse());

  const undo = () => {
    if (!history.length) return;
    setFuture((f) => [pages, ...f]);
    setPages(history[history.length - 1]);
    setHistory((h) => h.slice(0, -1));
  };

  const redo = () => {
    if (!future.length) return;
    setHistory((h) => [...h, pages]);
    setPages(future[0]);
    setFuture((f) => f.slice(1));
  };

  const resetAll = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(null);
    setPages([]);
    setHistory([]);
    setFuture([]);
    setJobId(null);
    setPreviewUrl(null);
    setError(null);
    resetJob();
  };

  const handleExport = async () => {
    if (!doc || pages.length === 0) return;
    setError(null);
    setPreviewUrl(null);
    try {
      const created = await startOrganize({
        document_id: doc.document_id,
        pages: pages.map((p) => ({ source_page: p.source_page, rotation: p.rotation })),
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Organize failed.');
    }
  };

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <UploadZone
        accept=".pdf,.docx,.doc"
        formatsLabel="PDF (native), DOCX/DOC (exports PDF)"
        maxSizeBytes={status.capabilities?.limits.max_file_size_bytes}
        uploadedDocs={doc ? [doc] : []}
        onUploaded={(docs) => void initFromDoc(docs[0])}
        onRemove={resetAll}
      />

      {loadingCount && (
        <p className="text-sm text-dm-muted">Rendering Word pages via LibreOffice…</p>
      )}

      {doc && pages.length > 0 && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={undo}
                disabled={!history.length}
                className="inline-flex items-center gap-1 rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary disabled:opacity-40"
              >
                <Undo2 className="h-3.5 w-3.5" /> Undo
              </button>
              <button
                type="button"
                onClick={redo}
                disabled={!future.length}
                className="inline-flex items-center gap-1 rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary disabled:opacity-40"
              >
                <Redo2 className="h-3.5 w-3.5" /> Redo
              </button>
              <button
                type="button"
                onClick={addBlank}
                className="inline-flex items-center gap-1 rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary"
              >
                <FilePlus className="h-3.5 w-3.5" /> Insert Blank
              </button>
              <button
                type="button"
                onClick={reverseAll}
                className="rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary"
              >
                Reverse Order
              </button>
            </div>
            <button
              type="button"
              onClick={() => void handleExport()}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-5 py-2 text-sm font-semibold text-white shadow-soft"
            >
              <LayoutGrid className="h-4 w-4" />
              Export Organized PDF ({pages.length}p)
            </button>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-5">
            {pages.slice(0, 60).map((item, idx) => (
              <div
                key={item.key}
                className="flex flex-col rounded-xl border border-dm-border bg-dm-secondary/50 p-2"
              >
                <div className="relative flex aspect-[3/4] items-center justify-center overflow-hidden rounded-lg bg-white">
                  {item.source_page === null ? (
                    <span className="text-xs font-semibold text-slate-400">Blank Page</span>
                  ) : (
                    <img
                      src={getDocumentThumbnailUrl(doc.document_id, item.source_page, 200)}
                      alt={`Page ${item.source_page}`}
                      loading="lazy"
                      className="h-full w-full object-contain transition-transform"
                      style={{ transform: `rotate(${item.rotation}deg)` }}
                    />
                  )}
                </div>
                <p className="mt-1.5 text-center font-mono text-[11px] text-dm-primary">
                  #{idx + 1} · {item.source_page === null ? 'Blank' : `Src p.${item.source_page}`}
                  {item.rotation ? ` (${item.rotation}°)` : ''}
                </p>
                <div className="mt-1.5 flex items-center justify-between gap-1">
                  <button
                    type="button"
                    disabled={idx === 0}
                    onClick={() => move(idx, -1)}
                    aria-label="Move left"
                    className="rounded border border-dm-border bg-dm-card p-1 disabled:opacity-35"
                  >
                    <ArrowLeft className="h-3 w-3" />
                  </button>
                  <button
                    type="button"
                    onClick={() => rotate(idx)}
                    aria-label="Rotate 90 degrees"
                    className="rounded border border-dm-border bg-dm-card p-1"
                  >
                    <RotateCw className="h-3 w-3" />
                  </button>
                  <button
                    type="button"
                    onClick={() => duplicate(idx)}
                    aria-label="Duplicate page"
                    className="rounded border border-dm-border bg-dm-card p-1"
                  >
                    <Copy className="h-3 w-3" />
                  </button>
                  <button
                    type="button"
                    disabled={pages.length <= 1}
                    onClick={() => remove(idx)}
                    aria-label="Remove page"
                    className="rounded border border-dm-border bg-dm-card p-1 hover:text-dm-error disabled:opacity-35"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                  <button
                    type="button"
                    disabled={idx === pages.length - 1}
                    onClick={() => move(idx, 1)}
                    aria-label="Move right"
                    className="rounded border border-dm-border bg-dm-card p-1 disabled:opacity-35"
                  >
                    <ArrowRight className="h-3 w-3" />
                  </button>
                </div>
              </div>
            ))}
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
            { label: 'Output Pages', value: String(job.metadata.output_pages ?? 0) },
            { label: 'Rotated', value: String(job.metadata.pages_rotated ?? 0) },
            { label: 'Blank Added', value: String(job.metadata.blank_pages_added ?? 0) },
          ]}
        />
      )}

      {previewUrl && <LivePreview url={previewUrl} title="Organized PDF Preview" />}
    </ToolPageShell>
  );
}
