import { useEffect, useRef, useState } from 'react';
import * as pdfjsLib from 'pdfjs-dist';
import pdfjsWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import {
  ChevronLeft,
  ChevronRight,
  Columns2,
  Loader2,
  Maximize2,
  Minimize2,
  PanelLeft,
  Search,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';

// Local bundled worker (zero external CDN requests)
pdfjsLib.GlobalWorkerOptions.workerSrc = pdfjsWorker;

interface LivePreviewProps {
  url: string;
  compareUrl?: string;
  title?: string;
  initialPage?: number;
}

function PdfCanvasPane({
  url,
  pageNumber,
  scale,
  fitMode,
  onDocLoaded,
  label,
}: {
  url: string;
  pageNumber: number;
  scale: number;
  fitMode: 'none' | 'width' | 'page';
  onDocLoaded?: (doc: pdfjsLib.PDFDocumentProxy) => void;
  label?: string;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const renderTaskRef = useRef<pdfjsLib.RenderTask | null>(null);
  const [pdfDoc, setPdfDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const onDocLoadedRef = useRef(onDocLoaded);
  onDocLoadedRef.current = onDocLoaded;

  useEffect(() => {
    let active = true;
    let loadedDoc: pdfjsLib.PDFDocumentProxy | null = null;
    setLoading(true);
    setError(null);
    const loadingTask = pdfjsLib.getDocument({
      url,
      withCredentials: true,
    });
    loadingTask.promise
      .then((doc) => {
        if (!active) {
          void doc.destroy();
          return;
        }
        loadedDoc = doc;
        setPdfDoc(doc);
        onDocLoadedRef.current?.(doc);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Unable to render PDF.');
        setLoading(false);
      });

    return () => {
      active = false;
      renderTaskRef.current?.cancel();
      if (loadedDoc) {
        void loadedDoc.destroy();
        loadedDoc = null;
      }
      void loadingTask.destroy();
    };
  }, [url]);

  useEffect(() => {
    if (!pdfDoc || !canvasRef.current || !containerRef.current) return;
    const safePage = Math.max(1, Math.min(pdfDoc.numPages, pageNumber));
    let cancelled = false;

    const renderPage = async () => {
      renderTaskRef.current?.cancel();
      const page = await pdfDoc.getPage(safePage);
      if (cancelled || !canvasRef.current || !containerRef.current) return;

      const baseVp = page.getViewport({ scale: 1 });
      const rect = containerRef.current.getBoundingClientRect();
      let computedScale = scale;
      if (fitMode === 'width' && rect.width > 40) {
        computedScale = (rect.width - 32) / baseVp.width;
      } else if (fitMode === 'page' && rect.width > 40 && rect.height > 40) {
        computedScale = Math.min((rect.width - 32) / baseVp.width, (rect.height - 32) / baseVp.height);
      }
      computedScale = Math.max(0.3, Math.min(3.0, computedScale));

      const outputScale = Math.min(window.devicePixelRatio || 1, 2);
      const viewport = page.getViewport({ scale: computedScale * outputScale });
      const canvas = canvasRef.current;
      canvas.width = Math.floor(viewport.width);
      canvas.height = Math.floor(viewport.height);
      canvas.style.width = `${Math.floor(viewport.width / outputScale)}px`;
      canvas.style.height = `${Math.floor(viewport.height / outputScale)}px`;

      const ctx = canvas.getContext('2d');
      if (!ctx) return;

      const task = page.render({ canvasContext: ctx, viewport });
      renderTaskRef.current = task;
      try {
        await task.promise;
      } catch {
        // render cancelled intentionally on rapid nav/zoom
      }
    };

    void renderPage();
    return () => {
      cancelled = true;
      renderTaskRef.current?.cancel();
    };
  }, [pdfDoc, pageNumber, scale, fitMode]);

  return (
    <div
      ref={containerRef}
      className="relative flex min-h-[420px] flex-1 flex-col items-center overflow-auto rounded-xl border border-dm-border bg-dm-bg/80 p-4"
    >
      {label && (
        <span className="mb-2 self-start rounded-full border border-dm-border bg-dm-card px-2.5 py-0.5 text-[11px] font-semibold text-dm-muted">
          {label}
        </span>
      )}
      {loading && (
        <div className="flex flex-1 items-center justify-center gap-2 text-sm text-dm-muted">
          <Loader2 className="h-5 w-5 animate-spin text-dm-accent" />
          Loading PDF locally…
        </div>
      )}
      {error && (
        <div className="flex flex-1 items-center justify-center text-sm text-dm-error">{error}</div>
      )}
      <canvas
        ref={canvasRef}
        className={`rounded shadow-soft ${loading || error ? 'hidden' : 'block'}`}
      />
    </div>
  );
}

export function LivePreview({ url, compareUrl, title = 'Document Preview', initialPage = 1 }: LivePreviewProps) {
  const wrapperRef = useRef<HTMLDivElement | null>(null);
  const [pdfDoc, setPdfDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null);
  const [numPages, setNumPages] = useState(0);
  const [page, setPage] = useState(initialPage);
  const [scale, setScale] = useState(1.1);
  const [fitMode, setFitMode] = useState<'none' | 'width' | 'page'>('width');
  const [showThumbs, setShowThumbs] = useState(false);
  const [compareMode, setCompareMode] = useState(Boolean(compareUrl));
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchHits, setSearchHits] = useState<number[]>([]);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    setPage(initialPage);
  }, [url, initialPage]);

  const handleDocLoaded = (doc: pdfjsLib.PDFDocumentProxy) => {
    setPdfDoc(doc);
    setNumPages(doc.numPages);
    setPage((prev) => Math.min(Math.max(1, prev), doc.numPages));
  };

  const searchTokenRef = useRef(0);

  const handleSearch = async () => {
    const q = searchQuery.trim().toLowerCase();
    const token = ++searchTokenRef.current;
    if (!q || !pdfDoc) {
      setSearchHits([]);
      return;
    }
    setSearching(true);
    const hits: number[] = [];
    const cap = Math.min(pdfDoc.numPages, 250);
    for (let i = 1; i <= cap; i++) {
      if (searchTokenRef.current !== token) return;
      const p = await pdfDoc.getPage(i);
      const tc = await p.getTextContent();
      const text = tc.items
        .map((it) => ('str' in it ? it.str : ''))
        .join(' ')
        .toLowerCase();
      if (text.includes(q)) hits.push(i);
    }
    if (searchTokenRef.current !== token) return;
    setSearchHits(hits);
    if (hits.length > 0) setPage(hits[0]);
    setSearching(false);
  };

  const toggleFullscreen = async () => {
    if (!wrapperRef.current) return;
    if (!document.fullscreenElement) {
      await wrapperRef.current.requestFullscreen();
      setIsFullscreen(true);
    } else {
      await document.exitFullscreen();
      setIsFullscreen(false);
    }
  };

  // Lazy windowed thumbnail indices around current page
  const thumbStart = Math.max(1, page - 4);
  const thumbEnd = Math.min(numPages, thumbStart + 9);
  const visibleThumbs = Array.from({ length: Math.max(0, thumbEnd - thumbStart + 1) }, (_, i) => thumbStart + i);

  return (
    <div
      ref={wrapperRef}
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.target instanceof HTMLInputElement) return;
        if (e.key === 'ArrowRight' || e.key === 'PageDown') {
          setPage((p) => Math.min(numPages || 1, p + 1));
        } else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
          setPage((p) => Math.max(1, p - 1));
        }
      }}
      className="flex flex-col gap-3 rounded-2xl border border-dm-border bg-dm-card p-3 sm:p-4"
      aria-label={title}
    >
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-dm-border pb-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setShowThumbs((v) => !v)}
            aria-label="Toggle page thumbnails"
            className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium ${
              showThumbs
                ? 'border-dm-accent bg-dm-accent/15 text-dm-accent'
                : 'border-dm-border bg-dm-secondary text-dm-muted hover:text-dm-primary'
            }`}
          >
            <PanelLeft className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page <= 1}
            aria-label="Previous page"
            className="rounded-lg border border-dm-border bg-dm-secondary p-1.5 text-dm-primary disabled:opacity-40"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="px-2 font-mono text-xs text-dm-primary">
            {numPages > 0 ? `${page} / ${numPages}` : '—'}
          </span>
          <button
            type="button"
            onClick={() => setPage((p) => Math.min(numPages || 1, p + 1))}
            disabled={page >= numPages}
            aria-label="Next page"
            className="rounded-lg border border-dm-border bg-dm-secondary p-1.5 text-dm-primary disabled:opacity-40"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>

        {/* Search */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void handleSearch();
          }}
          className="flex items-center gap-1.5"
        >
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-dm-muted" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search text…"
              className="w-36 rounded-lg border border-dm-border bg-dm-bg py-1 pl-8 pr-2 text-xs text-dm-primary focus:border-dm-accent focus:outline-none sm:w-44"
            />
          </div>
          <button
            type="submit"
            disabled={searching}
            className="rounded-lg border border-dm-border bg-dm-secondary px-2.5 py-1 text-xs font-medium text-dm-primary hover:border-dm-accent/50"
          >
            {searching ? '…' : 'Find'}
          </button>
          {searchHits.length > 0 && (
            <span className="text-[11px] text-dm-accent">
              {searchHits.length} p.{searchHits.slice(0, 3).join(',')}
            </span>
          )}
        </form>

        {/* Zoom & Layout */}
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => {
              setFitMode('none');
              setScale((s) => Math.max(0.4, Number((s - 0.15).toFixed(2))));
            }}
            aria-label="Zoom out"
            className="rounded-lg border border-dm-border bg-dm-secondary p-1.5 text-dm-primary"
          >
            <ZoomOut className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => setFitMode('width')}
            className={`rounded-lg border px-2 py-1 text-xs font-medium ${
              fitMode === 'width'
                ? 'border-dm-accent bg-dm-accent/15 text-dm-accent'
                : 'border-dm-border bg-dm-secondary text-dm-muted'
            }`}
          >
            Fit Width
          </button>
          <button
            type="button"
            onClick={() => setFitMode('page')}
            className={`rounded-lg border px-2 py-1 text-xs font-medium ${
              fitMode === 'page'
                ? 'border-dm-accent bg-dm-accent/15 text-dm-accent'
                : 'border-dm-border bg-dm-secondary text-dm-muted'
            }`}
          >
            Fit Page
          </button>
          <button
            type="button"
            onClick={() => {
              setFitMode('none');
              setScale((s) => Math.min(2.5, Number((s + 0.15).toFixed(2))));
            }}
            aria-label="Zoom in"
            className="rounded-lg border border-dm-border bg-dm-secondary p-1.5 text-dm-primary"
          >
            <ZoomIn className="h-4 w-4" />
          </button>
          {compareUrl && (
            <button
              type="button"
              onClick={() => setCompareMode((v) => !v)}
              aria-label="Toggle side-by-side comparison"
              className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium ${
                compareMode
                  ? 'border-dm-accent bg-dm-accent/15 text-dm-accent'
                  : 'border-dm-border bg-dm-secondary text-dm-muted'
              }`}
            >
              <Columns2 className="h-4 w-4" />
            </button>
          )}
          <button
            type="button"
            onClick={() => void toggleFullscreen()}
            aria-label="Toggle fullscreen"
            className="rounded-lg border border-dm-border bg-dm-secondary p-1.5 text-dm-primary"
          >
            {isFullscreen ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* Main Body */}
      <div className="flex min-h-[460px] gap-3">
        {showThumbs && numPages > 0 && (
          <aside className="hidden w-24 shrink-0 flex-col gap-2 overflow-y-auto rounded-xl border border-dm-border bg-dm-secondary/50 p-2 sm:flex">
            {visibleThumbs.map((pno) => (
              <button
                key={pno}
                type="button"
                onClick={() => setPage(pno)}
                className={`rounded-lg border px-2 py-3 font-mono text-xs transition ${
                  pno === page
                    ? 'border-dm-accent bg-dm-accent/15 font-semibold text-dm-accent'
                    : 'border-dm-border bg-dm-card text-dm-muted hover:text-dm-primary'
                }`}
              >
                Page {pno}
              </button>
            ))}
            {numPages > visibleThumbs.length && (
              <p className="px-1 text-center text-[10px] text-dm-muted">
                Showing {thumbStart}–{thumbEnd} of {numPages}
              </p>
            )}
          </aside>
        )}

        <div className="flex flex-1 flex-col gap-3 lg:flex-row">
          <PdfCanvasPane
            url={url}
            pageNumber={page}
            scale={scale}
            fitMode={fitMode}
            onDocLoaded={handleDocLoaded}
            label={compareUrl && compareMode ? 'Original' : undefined}
          />
          {compareUrl && compareMode && (
            <PdfCanvasPane
              url={compareUrl}
              pageNumber={page}
              scale={scale}
              fitMode={fitMode}
              label="Processed Output"
            />
          )}
        </div>
      </div>
    </div>
  );
}
