import { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Plus,
  Search,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { ProcessingPanel } from '../../components/processing/ProcessingPanel';
import { ResultsPanel } from '../../components/results/ResultsPanel';
import { LivePreview } from '../../components/preview/LivePreview';
import { SmartDateReplacePanel } from '../../components/smart-replace/SmartDateReplacePanel';
import { PageNumbersPanel } from '../../components/smart-replace/PageNumbersPanel';
import { ImageOcrEditPanel } from '../../components/smart-replace/ImageOcrEditPanel';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import { useToast } from '../../components/common/Toast';
import {
  analyzeSmartReplace,
  cancelJob,
  deleteDocument,
  formatBytes,
  getDocumentFileUrl,
  startSmartReplace,
} from '../../services/api';
import type { DocumentInfo, ReplaceRuleInput, SmartReplaceAnalysis } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'smart-replace')!;

function makeRule(id: number, find_text = '', replace_text = ''): ReplaceRuleInput {
  return {
    rule_id: `rule_${id}_${Date.now()}`,
    find_text,
    replace_text,
    case_sensitive: false,
    whole_word: false,
  };
}

export default function SmartReplacePage() {
  const status = useBackendStatus();
  const { notify } = useToast();
  const [activeTab, setActiveTab] = useState<'text' | 'dates' | 'pages' | 'image-ocr'>('text');
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [rules, setRules] = useState<ReplaceRuleInput[]>([
    makeRule(1),
  ]);
  const [pageRange, setPageRange] = useState('');
  const [analyzing, setAnalyzing] = useState(false);
  const [analysis, setAnalysis] = useState<SmartReplaceAnalysis | null>(null);
  const [excludedIds, setExcludedIds] = useState<Set<string>>(new Set());
  const [jobId, setJobId] = useState<string | null>(null);
  const [previewOutputUrl, setPreviewOutputUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const invalidateResults = () => {
    setAnalysis(null);
    setExcludedIds(new Set());
    setJobId(null);
    setPreviewOutputUrl(null);
    setError(null);
    resetJob();
  };

  const resetAll = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(null);
    invalidateResults();
  };

  const updateRule = (id: string, patch: Partial<ReplaceRuleInput>) => {
    setRules((prev) => prev.map((r) => (r.rule_id === id ? { ...r, ...patch } : r)));
    invalidateResults();
  };

  const handleAddRule = (preset?: { find: string; replace: string }) => {
    setRules((prev) => [...prev, makeRule(prev.length + 1, preset?.find ?? '', preset?.replace ?? '')]);
    invalidateResults();
  };

  const handleRemoveRule = (id: string) => {
    setRules((prev) => (prev.length > 1 ? prev.filter((r) => r.rule_id !== id) : prev));
    invalidateResults();
  };

  const validRules = rules.filter((r) => r.find_text.length > 0 && r.find_text.trim().length > 0);

  const handleAnalyze = async () => {
    if (!doc) return;
    if (validRules.length === 0) {
      setError('Enter at least one text value to find.');
      return;
    }
    setError(null);
    setAnalyzing(true);
    setAnalysis(null);
    setExcludedIds(new Set());
    try {
      const res = await analyzeSmartReplace({
        document_id: doc.document_id,
        rules: validRules,
        page_range: pageRange.trim() || undefined,
      });
      setAnalysis(res);
      if (res.matches_count === 0) {
        notify('No matching text was found for the current rules.', 'warning');
      } else {
        notify(`Detected ${res.matches_count} match(es). Review below before applying.`, 'success');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Analysis failed.');
    } finally {
      setAnalyzing(false);
    }
  };

  const handleApply = async () => {
    if (!doc || validRules.length === 0) return;
    setError(null);
    setPreviewOutputUrl(null);
    try {
      const created = await startSmartReplace({
        document_id: doc.document_id,
        rules: validRules,
        page_range: pageRange.trim() || undefined,
        excluded_match_ids: Array.from(excludedIds),
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start replacement job.');
    }
  };

  const toggleExclude = (matchId: string) => {
    setExcludedIds((prev) => {
      const next = new Set(prev);
      if (next.has(matchId)) next.delete(matchId);
      else next.add(matchId);
      return next;
    });
  };

  const isRunning =
    job && ['queued', 'uploading', 'validating', 'processing', 'finalizing'].includes(job.status);

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <div
        role="tablist"
        aria-label="Smart Replace modes"
        className="flex flex-wrap gap-2 rounded-2xl border border-dm-border bg-dm-card p-2"
      >
        {(
          [
            ['text', 'Text Replace'],
            ['dates', 'Smart Dates'],
            ['pages', 'Page Numbers'],
            ['image-ocr', 'Image OCR Edit'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            role="tab"
            type="button"
            aria-selected={activeTab === id}
            onClick={() => setActiveTab(id)}
            className={`rounded-xl px-4 py-2 text-xs font-semibold transition sm:text-sm ${
              activeTab === id
                ? 'bg-gradient-to-r from-dm-accent to-dm-violet text-white shadow-soft'
                : 'text-dm-muted hover:bg-dm-secondary hover:text-dm-primary'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {activeTab === 'dates' && (
        <SmartDateReplacePanel maxFileBytes={status.capabilities?.limits.max_file_size_bytes} />
      )}
      {activeTab === 'pages' && (
        <PageNumbersPanel maxFileBytes={status.capabilities?.limits.max_file_size_bytes} />
      )}
      {activeTab === 'image-ocr' && (
        <ImageOcrEditPanel maxFileBytes={status.capabilities?.limits.max_file_size_bytes} />
      )}

      {activeTab === 'text' && (
        <>
          <UploadZone
        accept=".pdf,.docx,.doc"
        formatsLabel="PDF, DOCX, DOC (LibreOffice → PDF)"
        maxSizeBytes={status.capabilities?.limits.max_file_size_bytes}
        uploadedDocs={doc ? [doc] : []}
        onUploaded={(docs) => {
          setDoc(docs[0]);
          setAnalysis(null);
          setExcludedIds(new Set());
          setJobId(null);
          setPreviewOutputUrl(null);
          setError(null);
          resetJob();
        }}
        onRemove={resetAll}
        onReplace={() => {
          if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
          setAnalysis(null);
          setJobId(null);
          setPreviewOutputUrl(null);
        }}
      />

      {doc && doc.is_encrypted && (
        <div className="rounded-xl border border-dm-error/40 bg-dm-error/10 p-4 text-sm text-dm-error">
          This PDF is password-protected. DocMorph does not crack or bypass passwords.
        </div>
      )}

      {doc && !doc.is_encrypted && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-base font-semibold text-dm-primary">Replacement Rules</h2>
              <p className="text-xs text-dm-muted">
                Rules execute in a single pass against the original document to prevent cascading
                replacements. PDF matches are genuinely purged via content-stream redactions.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => handleAddRule({ find: 'Rahul Sharma', replace: 'Aarav Patel' })}
                className="rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-muted hover:border-dm-accent/50 hover:text-dm-primary"
              >
                + Example Name
              </button>
              <button
                type="button"
                onClick={() => handleAddRule({ find: '2400112001', replace: '2400112050' })}
                className="rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-muted hover:border-dm-accent/50 hover:text-dm-primary"
              >
                + Example Roll No.
              </button>
              <button
                type="button"
                onClick={() => handleAddRule()}
                className="inline-flex items-center gap-1 rounded-lg bg-dm-accent/15 px-3 py-1.5 text-xs font-semibold text-dm-accent hover:bg-dm-accent/25"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Rule
              </button>
            </div>
          </div>

          <div className="space-y-3">
            {rules.map((rule, idx) => (
              <div
                key={rule.rule_id}
                className="rounded-xl border border-dm-border bg-dm-secondary/50 p-3.5"
              >
                <div className="grid gap-3 md:grid-cols-[1fr_1fr_auto] md:items-end">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-dm-muted">
                      Rule #{idx + 1} — Find existing text
                    </label>
                    <input
                      type="text"
                      value={rule.find_text}
                      onChange={(e) => updateRule(rule.rule_id, { find_text: e.target.value })}
                      placeholder="e.g., Rahul Sharma or 2400112001"
                      className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary focus:border-dm-accent focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-dm-muted">
                      Replace with
                    </label>
                    <input
                      type="text"
                      value={rule.replace_text}
                      onChange={(e) => updateRule(rule.rule_id, { replace_text: e.target.value })}
                      placeholder="e.g., Aarav Patel or 2400112050"
                      className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary focus:border-dm-accent focus:outline-none"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => handleRemoveRule(rule.rule_id)}
                    disabled={rules.length === 1}
                    aria-label={`Remove rule ${idx + 1}`}
                    className="inline-flex h-9 items-center justify-center rounded-lg border border-dm-border bg-dm-card px-3 text-dm-muted hover:border-dm-error/50 hover:text-dm-error disabled:opacity-40"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>

                <div className="mt-2.5 flex flex-wrap items-center justify-between gap-3 text-xs text-dm-muted">
                  <div className="flex flex-wrap gap-4">
                    <label className="inline-flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={rule.case_sensitive}
                        onChange={(e) =>
                          updateRule(rule.rule_id, { case_sensitive: e.target.checked })
                        }
                        className="rounded border-dm-border accent-dm-accent"
                      />
                      Case-sensitive
                    </label>
                    <label className="inline-flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={rule.whole_word}
                        onChange={(e) => updateRule(rule.rule_id, { whole_word: e.target.checked })}
                        className="rounded border-dm-border accent-dm-accent"
                      />
                      Whole word only
                    </label>
                  </div>
                  {analysis?.rule_counts && rule.rule_id in analysis.rule_counts && (
                    <span
                      className={`rounded-full px-2.5 py-0.5 font-mono text-[11px] font-semibold ${
                        analysis.rule_counts[rule.rule_id] > 0
                          ? 'bg-dm-success/15 text-dm-success'
                          : 'bg-dm-warning/15 text-dm-warning'
                      }`}
                    >
                      {analysis.rule_counts[rule.rule_id]} match(es)
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>

          {doc.extension === '.pdf' && (
            <div className="max-w-xs">
              <label htmlFor="sr-page-range" className="mb-1 block text-xs font-medium text-dm-muted">
                Target pages (optional — leave blank for all {doc.page_count} pages)
              </label>
              <input
                id="sr-page-range"
                type="text"
                value={pageRange}
                onChange={(e) => {
                  setPageRange(e.target.value);
                  invalidateResults();
                }}
                placeholder="e.g., 1, 2-5"
                className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary focus:border-dm-accent focus:outline-none"
              />
            </div>
          )}

          <div className="flex flex-wrap gap-3 pt-2">
            <button
              type="button"
              disabled={analyzing || validRules.length === 0}
              onClick={() => void handleAnalyze()}
              className="inline-flex items-center gap-2 rounded-xl border border-dm-accent bg-dm-accent/15 px-5 py-2.5 text-sm font-semibold text-dm-accent transition hover:bg-dm-accent hover:text-white disabled:opacity-50"
            >
              <Search className="h-4 w-4" />
              {analyzing ? 'Scanning document…' : 'Analyze & Preview Matches'}
            </button>

            <button
              type="button"
              disabled={Boolean(isRunning) || validRules.length === 0}
              onClick={() => void handleApply()}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft transition hover:opacity-95 disabled:opacity-50"
            >
              <Sparkles className="h-4 w-4" />
              Apply Replacements
            </button>
          </div>

          <p className="text-[11px] text-dm-muted">
            Use Smart Replace strictly for authorized document updates, personal templates, and
            legitimate edits.
          </p>
        </section>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-dm-error/40 bg-dm-error/10 px-4 py-3 text-sm text-dm-error"
        >
          {error}
        </div>
      )}

      {analysis && (
        <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-dm-primary">
                Detected Matches ({analysis.matches_count})
              </h2>
              <p className="text-xs text-dm-muted">
                Pages analyzed: {analysis.pages_analyzed}
                {analysis.pages_with_matches.length > 0
                  ? ` · Matching pages: ${analysis.pages_with_matches.join(', ')}`
                  : ''}
                {excludedIds.size > 0 ? ` · ${excludedIds.size} excluded` : ''}
              </p>
            </div>
          </div>

          {analysis.warnings.map((w, i) => (
            <div
              key={i}
              className="flex items-start gap-2 rounded-xl border border-dm-warning/40 bg-dm-warning/10 p-3 text-xs text-dm-warning"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{w}</span>
            </div>
          ))}

          {analysis.matches.length > 0 && (
            <div className="max-h-96 space-y-2 overflow-y-auto pr-1">
              {analysis.matches.map((m) => {
                const excluded = excludedIds.has(m.match_id) || m.safety === 'skipped';
                return (
                  <label
                    key={m.match_id}
                    className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 text-sm transition ${
                      excluded
                        ? 'border-dm-border bg-dm-bg/50 opacity-65'
                        : 'border-dm-border bg-dm-secondary/60 hover:border-dm-accent/40'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={!excluded}
                      disabled={m.safety === 'skipped'}
                      onChange={() => toggleExclude(m.match_id)}
                      className="mt-1 accent-dm-accent"
                    />
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="rounded bg-dm-bg px-2 py-0.5 font-mono text-dm-muted">
                          {m.location ?? `Page ${m.page}`}
                        </span>
                        <span className="font-semibold text-dm-error line-through">
                          {m.matched_text}
                        </span>
                        <span className="text-dm-muted">→</span>
                        <span className="font-semibold text-dm-success">{m.replace_text || '(delete)'}</span>
                        {m.safety === 'safe' && (
                          <CheckCircle2 className="h-3.5 w-3.5 text-dm-success" />
                        )}
                        {m.safety === 'warning' && (
                          <span className="rounded-full bg-dm-warning/15 px-2 py-0.5 text-[10px] font-semibold text-dm-warning">
                            Review
                          </span>
                        )}
                        {m.safety === 'skipped' && (
                          <span className="rounded-full bg-dm-error/15 px-2 py-0.5 text-[10px] font-semibold text-dm-error">
                            Auto-skipped
                          </span>
                        )}
                      </div>
                      <p className="truncate text-xs text-dm-muted">{m.context}</p>
                      {m.warnings.map((w, wi) => (
                        <p key={wi} className="text-[11px] text-dm-warning">
                          {w}
                        </p>
                      ))}
                    </div>
                  </label>
                );
              })}
            </div>
          )}
        </section>
      )}

      {job && job.status !== 'completed' && (
        <ProcessingPanel
          job={job}
          onCancel={() => void cancelJob(job.job_id).catch(() => undefined)}
        />
      )}

      {job && job.status === 'completed' && (
        <ResultsPanel
          job={job}
          onPreview={(url) => setPreviewOutputUrl(url)}
          onReset={resetAll}
          stats={[
            { label: 'Pages Analyzed', value: String(job.metadata.pages_analyzed ?? 0) },
            { label: 'Matches Detected', value: String(job.metadata.total_matches ?? 0) },
            { label: 'Replaced', value: String(job.metadata.succeeded ?? 0) },
            { label: 'Skipped / Failed', value: `${job.metadata.skipped ?? 0} / ${job.metadata.failed ?? 0}` },
            { label: 'Original Size', value: formatBytes(Number(job.metadata.original_size_bytes ?? 0)) },
            { label: 'Output Size', value: formatBytes(Number(job.metadata.output_size_bytes ?? 0)) },
            { label: 'Duration', value: `${job.metadata.duration_seconds ?? job.elapsed_seconds ?? 0}s` },
            {
              label: 'Mode',
              value:
                job.metadata.redaction_mode === 'unchanged_original_copy'
                  ? 'Unchanged Copy'
                  : job.metadata.redaction_mode === 'true_content_removal'
                    ? 'True PDF Redaction'
                    : 'OOXML Run-Preserving',
            },
          ]}
        />
      )}

      {doc && doc.extension === '.pdf' && !doc.is_encrypted && (
        <LivePreview
          url={getDocumentFileUrl(doc.document_id)}
          compareUrl={previewOutputUrl ?? undefined}
          title="Smart Replace Live Preview"
        />
      )}
        </>
      )}
    </ToolPageShell>
  );
}
