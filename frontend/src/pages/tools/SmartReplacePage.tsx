import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Hash,
  Plus,
  Redo2,
  RotateCcw,
  Search,
  Sparkles,
  Trash2,
  Undo2,
} from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { ProcessingPanel } from '../../components/processing/ProcessingPanel';
import { ResultsPanel } from '../../components/results/ResultsPanel';
import { LivePreview } from '../../components/preview/LivePreview';
import {
  DateInput,
  dmyToIso,
  isValidDmyDate,
  validateDmyDate,
} from '../../components/smart-replace/DateInput';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useJobMonitor } from '../../hooks/useJobMonitor';
import { useToast } from '../../components/common/Toast';
import {
  analyzeSmartReplaceWorkspace,
  applySmartReplaceWorkspace,
  cancelJob,
  deleteDocument,
  formatBytes,
  getDocumentPreviewPdfUrl,
} from '../../services/api';
import type { DocumentInfo, ReplaceRuleInput } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'smart-replace')!;

interface DateRule {
  rule_id: string;
  old_date: string;
  new_date: string;
  ambiguous: boolean;
  confirmed: boolean;
}

interface PageNumState {
  enabled: boolean;
  mode: 'add' | 'remove' | 'replace' | 'restart';
  fmt: 'numeric' | 'roman_lower' | 'roman_upper' | 'page_x_of_y' | 'x_of_y';
  start_number: number;
  position: 'header' | 'footer';
  alignment: 'left' | 'center' | 'right';
  font_name: string;
  font_size: number;
  color_hex: string;
  skip_first_page: boolean;
}

interface PendingState {
  textRules: ReplaceRuleInput[];
  dateRules: DateRule[];
  pageNumbers: PageNumState;
  pageRange: string;
}

function makeRule(id: number, find_text = '', replace_text = ''): ReplaceRuleInput {
  return {
    rule_id: `rule_${id}_${Date.now()}`,
    find_text,
    replace_text,
    case_sensitive: false,
    whole_word: false,
  };
}

const DEFAULT_PAGE_NUMS: PageNumState = {
  enabled: false,
  mode: 'add',
  fmt: 'numeric',
  start_number: 1,
  position: 'footer',
  alignment: 'center',
  font_name: 'helv',
  font_size: 10,
  color_hex: '#334155',
  skip_first_page: false,
};

function initialPending(): PendingState {
  return {
    textRules: [makeRule(1)],
    dateRules: [],
    pageNumbers: { ...DEFAULT_PAGE_NUMS },
    pageRange: '',
  };
}

export default function SmartReplacePage() {
  const status = useBackendStatus();
  const { notify } = useToast();

  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const [activeTab, setActiveTab] = useState<'text' | 'dates' | 'pages'>('text');

  // Shared pending workspace state with Undo/Redo
  const [pending, setPending] = useState<PendingState>(initialPending);
  const [history, setHistory] = useState<PendingState[]>([]);
  const [future, setFuture] = useState<PendingState[]>([]);

  // Analysis & Review
  const [analyzing, setAnalyzing] = useState(false);
  const [analysis, setAnalysis] = useState<Awaited<
    ReturnType<typeof analyzeSmartReplaceWorkspace>
  > | null>(null);
  const [excludedIds, setExcludedIds] = useState<Set<string>>(new Set());

  // Job & preview
  const [jobId, setJobId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { job, reset: resetJob } = useJobMonitor(jobId);

  const invalidateOutput = () => {
    setAnalysis(null);
    setExcludedIds(new Set());
    setJobId(null);
    setPreviewUrl(null);
    setError(null);
    resetJob();
  };

  const updatePending = (updater: (prev: PendingState) => PendingState) => {
    setPending((prev) => {
      const next = updater(prev);
      setHistory((h) => [...h.slice(-19), prev]);
      setFuture([]);
      return next;
    });
    invalidateOutput();
  };

  const undo = () => {
    if (!history.length) return;
    setFuture((f) => [pending, ...f]);
    setPending(history[history.length - 1]);
    setHistory((h) => h.slice(0, -1));
    invalidateOutput();
  };

  const redo = () => {
    if (!future.length) return;
    setHistory((h) => [...h, pending]);
    setPending(future[0]);
    setFuture((f) => f.slice(1));
    invalidateOutput();
  };

  const resetChangesOnly = () => {
    setHistory((h) => [...h.slice(-19), pending]);
    setFuture([]);
    setPending(initialPending());
    invalidateOutput();
  };

  const resetAll = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(null);
    setPending(initialPending());
    setHistory([]);
    setFuture([]);
    invalidateOutput();
  };

  const handleUploaded = (uploaded: DocumentInfo) => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(uploaded);
    setPending(initialPending());
    setHistory([]);
    setFuture([]);
    setActiveTab('text');
    invalidateOutput();
  };

  const activeTextRules = useMemo(
    () => pending.textRules.filter((r) => r.find_text.length > 0 && r.find_text.trim().length > 0),
    [pending.textRules],
  );
  const activeDateRules = useMemo(
    () =>
      pending.dateRules.filter(
        (d) =>
          d.old_date.trim().length > 0 &&
          isValidDmyDate(d.new_date) &&
          (!d.ambiguous || d.confirmed),
      ),
    [pending.dateRules],
  );
  const invalidDateRuleExists = useMemo(
    () =>
      pending.dateRules.some((d) => {
        const newInvalid = d.new_date.trim().length > 0 && validateDmyDate(d.new_date) !== null;
        const oldNumeric = /^\d{2}\/\d{2}\/\d{4}$/.test(d.old_date.trim());
        const oldInvalid = oldNumeric && validateDmyDate(d.old_date) !== null;
        return newInvalid || oldInvalid;
      }),
    [pending.dateRules],
  );
  const serializeDateRules = (rules: DateRule[]) =>
    rules.map((d) => ({
      ...d,
      new_date: dmyToIso(d.new_date) ?? d.new_date,
    }));

  const totalPendingOps =
    activeTextRules.length + activeDateRules.length + (pending.pageNumbers.enabled ? 1 : 0);

  const handleAnalyzeAll = async () => {
    if (!doc) return;
    if (invalidDateRuleExists) {
      setError('Fix invalid calendar date(s) in Smart Dates (use valid DD/MM/YYYY).');
      setActiveTab('dates');
      return;
    }
    setError(null);
    setAnalyzing(true);
    setJobId(null);
    resetJob();
    try {
      const res = await analyzeSmartReplaceWorkspace({
        document_id: doc.document_id,
        text_rules: activeTextRules as unknown as Array<Record<string, unknown>>,
        date_rules: serializeDateRules(activeDateRules) as unknown as Array<Record<string, unknown>>,
        page_numbers: pending.pageNumbers.enabled
          ? (pending.pageNumbers as unknown as Record<string, unknown>)
          : null,
        page_range: pending.pageRange.trim() || undefined,
      });
      setAnalysis(res);
      notify(
        res.conflicts.length > 0
          ? `Analysis complete with ${res.conflicts.length} conflict(s) to review.`
          : 'All pending changes analyzed. Review below before applying.',
        res.conflicts.length > 0 ? 'warning' : 'success',
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Workspace analysis failed.');
    } finally {
      setAnalyzing(false);
    }
  };

  const handleApplyAll = async () => {
    if (!doc) return;
    if (totalPendingOps === 0) {
      setError('Configure at least one change before applying.');
      return;
    }
    if (invalidDateRuleExists) {
      setError('Fix invalid calendar date(s) in Smart Dates (use valid DD/MM/YYYY).');
      setActiveTab('dates');
      return;
    }
    setError(null);
    setPreviewUrl(null);
    try {
      const created = await applySmartReplaceWorkspace({
        document_id: doc.document_id,
        text_rules: activeTextRules as unknown as Array<Record<string, unknown>>,
        date_rules: serializeDateRules(activeDateRules) as unknown as Array<Record<string, unknown>>,
        excluded_match_ids: Array.from(excludedIds),
        page_numbers: pending.pageNumbers.enabled
          ? (pending.pageNumbers as unknown as Record<string, unknown>)
          : null,
        page_range: pending.pageRange.trim() || undefined,
      });
      setJobId(created.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to apply unified changes.');
    }
  };

  const isRunning =
    job && ['queued', 'uploading', 'validating', 'processing', 'finalizing'].includes(job.status);

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      {/* Single-upload shared session */}
      <UploadZone
        accept=".pdf,.docx,.doc"
        formatsLabel="PDF, DOCX, DOC"
        maxSizeBytes={status.capabilities?.limits.max_file_size_bytes}
        uploadedDocs={doc ? [doc] : []}
        onUploaded={(docs) => handleUploaded(docs[0])}
        onRemove={resetAll}
      />

      {doc && !doc.is_encrypted && (
        <>
          {/* Unified Pending Changes Bar */}
          <div className="flex flex-col gap-3 rounded-2xl border border-dm-border bg-dm-card p-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-semibold text-dm-primary">Pending Changes:</span>
              <span className="rounded-full bg-dm-secondary px-2.5 py-1 text-dm-muted">
                Text: <strong className="text-dm-primary">{activeTextRules.length}</strong>
              </span>
              <span className="rounded-full bg-dm-secondary px-2.5 py-1 text-dm-muted">
                Dates: <strong className="text-dm-primary">{activeDateRules.length}</strong>
              </span>
              <span className="rounded-full bg-dm-secondary px-2.5 py-1 text-dm-muted">
                Page #:{' '}
                <strong className="text-dm-primary">
                  {pending.pageNumbers.enabled ? pending.pageNumbers.mode : 'Off'}
                </strong>
              </span>
              <span className="rounded-full border border-dm-accent/30 bg-dm-accent/10 px-2.5 py-1 font-mono text-[11px] text-dm-accent">
                Output: {doc.extension === '.pdf' ? '.PDF' : '.DOCX (native)'}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={undo}
                disabled={!history.length}
                aria-label="Undo pending change"
                className="inline-flex items-center gap-1 rounded-lg border border-dm-border bg-dm-secondary px-2.5 py-1.5 text-xs font-medium text-dm-primary disabled:opacity-40"
              >
                <Undo2 className="h-3.5 w-3.5" /> Undo
              </button>
              <button
                type="button"
                onClick={redo}
                disabled={!future.length}
                aria-label="Redo pending change"
                className="inline-flex items-center gap-1 rounded-lg border border-dm-border bg-dm-secondary px-2.5 py-1.5 text-xs font-medium text-dm-primary disabled:opacity-40"
              >
                <Redo2 className="h-3.5 w-3.5" /> Redo
              </button>
              <button
                type="button"
                onClick={resetChangesOnly}
                className="inline-flex items-center gap-1 rounded-lg border border-dm-border bg-dm-secondary px-2.5 py-1.5 text-xs font-medium text-dm-muted hover:text-dm-error"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Reset Changes
              </button>
            </div>
          </div>

          {/* Three evenly arranged persistent workspace tabs */}
          <div
            role="tablist"
            aria-label="Smart Replace workspace sections"
            className="grid grid-cols-1 gap-2 rounded-2xl border border-dm-border bg-dm-card p-2 sm:grid-cols-3"
          >
            {(
              [
                ['text', 'Text Replace', Sparkles],
                ['dates', 'Smart Dates', Calendar],
                ['pages', 'Page Numbers', Hash],
              ] as const
            ).map(([id, label, Icon]) => (
              <button
                key={id}
                role="tab"
                type="button"
                aria-selected={activeTab === id}
                onClick={() => setActiveTab(id)}
                className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold transition sm:text-sm ${
                  activeTab === id
                    ? 'bg-gradient-to-r from-dm-accent to-dm-violet text-white shadow-soft'
                    : 'text-dm-muted hover:bg-dm-secondary hover:text-dm-primary'
                }`}
              >
                <Icon className="h-4 w-4" aria-hidden="true" />
                {label}
              </button>
            ))}
          </div>

          {/* Active Section Configuration Panel */}
          <section className="space-y-4 rounded-2xl border border-dm-border bg-dm-card p-5 sm:p-6">
            {activeTab === 'text' && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-base font-semibold text-dm-primary">Text Replacement Rules</h2>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        updatePending((p) => ({
                          ...p,
                          textRules: [
                            ...p.textRules,
                            makeRule(p.textRules.length + 1, 'Rahul Sharma', 'Aarav Patel'),
                          ],
                        }))
                      }
                      className="rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs text-dm-muted hover:text-dm-primary"
                    >
                      + Example Name
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        updatePending((p) => ({
                          ...p,
                          textRules: [
                            ...p.textRules,
                            makeRule(p.textRules.length + 1, '2400112001', '2400112050'),
                          ],
                        }))
                      }
                      className="rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs text-dm-muted hover:text-dm-primary"
                    >
                      + Example Roll No.
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        updatePending((p) => ({
                          ...p,
                          textRules: [...p.textRules, makeRule(p.textRules.length + 1)],
                        }))
                      }
                      className="inline-flex items-center gap-1 rounded-lg bg-dm-accent/15 px-3 py-1.5 text-xs font-semibold text-dm-accent"
                    >
                      <Plus className="h-3.5 w-3.5" /> Add Rule
                    </button>
                  </div>
                </div>

                {pending.textRules.map((rule, idx) => (
                  <div
                    key={rule.rule_id}
                    className="rounded-xl border border-dm-border bg-dm-secondary/50 p-3.5"
                  >
                    <div className="grid gap-3 md:grid-cols-[1fr_1fr_auto] md:items-end">
                      <div>
                        <label className="mb-1 block text-xs text-dm-muted">
                          Rule #{idx + 1} — Find
                        </label>
                        <input
                          type="text"
                          value={rule.find_text}
                          onChange={(e) =>
                            updatePending((p) => ({
                              ...p,
                              textRules: p.textRules.map((r) =>
                                r.rule_id === rule.rule_id
                                  ? { ...r, find_text: e.target.value }
                                  : r,
                              ),
                            }))
                          }
                          placeholder="e.g., Rahul Sharma or 2400112001"
                          className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs text-dm-muted">Replace with</label>
                        <input
                          type="text"
                          value={rule.replace_text}
                          onChange={(e) =>
                            updatePending((p) => ({
                              ...p,
                              textRules: p.textRules.map((r) =>
                                r.rule_id === rule.rule_id
                                  ? { ...r, replace_text: e.target.value }
                                  : r,
                              ),
                            }))
                          }
                          placeholder="e.g., Aarav Patel or 2400112050"
                          className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                        />
                      </div>
                      <button
                        type="button"
                        disabled={pending.textRules.length === 1}
                        onClick={() =>
                          updatePending((p) => ({
                            ...p,
                            textRules: p.textRules.filter((r) => r.rule_id !== rule.rule_id),
                          }))
                        }
                        aria-label={`Remove rule ${idx + 1}`}
                        className="h-9 rounded-lg border border-dm-border bg-dm-card px-3 text-dm-muted hover:text-dm-error disabled:opacity-40"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-dm-muted">
                      <div className="flex gap-4">
                        <label className="inline-flex items-center gap-1.5">
                          <input
                            type="checkbox"
                            checked={rule.case_sensitive}
                            onChange={(e) =>
                              updatePending((p) => ({
                                ...p,
                                textRules: p.textRules.map((r) =>
                                  r.rule_id === rule.rule_id
                                    ? { ...r, case_sensitive: e.target.checked }
                                    : r,
                                ),
                              }))
                            }
                            className="accent-dm-accent"
                          />
                          Case-sensitive
                        </label>
                        <label className="inline-flex items-center gap-1.5">
                          <input
                            type="checkbox"
                            checked={rule.whole_word}
                            onChange={(e) =>
                              updatePending((p) => ({
                                ...p,
                                textRules: p.textRules.map((r) =>
                                  r.rule_id === rule.rule_id
                                    ? { ...r, whole_word: e.target.checked }
                                    : r,
                                ),
                              }))
                            }
                            className="accent-dm-accent"
                          />
                          Whole word
                        </label>
                      </div>
                      {analysis?.text_and_date_analysis?.rule_counts &&
                        rule.rule_id in analysis.text_and_date_analysis.rule_counts && (
                          <span className="rounded-full bg-dm-accent/15 px-2.5 py-0.5 font-mono text-[11px] text-dm-accent">
                            {analysis.text_and_date_analysis.rule_counts[rule.rule_id]} match(es)
                          </span>
                        )}
                    </div>
                  </div>
                ))}

                {doc.extension === '.pdf' && (
                  <div className="max-w-xs">
                    <label className="mb-1 block text-xs text-dm-muted">
                      Target page range (optional)
                    </label>
                    <input
                      type="text"
                      value={pending.pageRange}
                      onChange={(e) => updatePending((p) => ({ ...p, pageRange: e.target.value }))}
                      placeholder="e.g., 1, 2-5"
                      className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                    />
                  </div>
                )}
              </div>
            )}

            {activeTab === 'dates' && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-base font-semibold text-dm-primary">Smart Date Rules</h2>
                    <p className="text-xs text-dm-muted">
                      Click “Analyze All Changes” below to detect dates automatically, or add a rule
                      directly. Ambiguous dates (e.g. 05/08/2026) require confirmation.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      updatePending((p) => ({
                        ...p,
                        dateRules: [
                          ...p.dateRules,
                          {
                            rule_id: `date_${Date.now()}`,
                            old_date: '',
                            new_date: '',
                            ambiguous: false,
                            confirmed: true,
                          },
                        ],
                      }))
                    }
                    className="inline-flex items-center gap-1 rounded-lg bg-dm-accent/15 px-3 py-1.5 text-xs font-semibold text-dm-accent"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add Date Rule
                  </button>
                </div>

                {analysis?.detected_dates && analysis.detected_dates.length > 0 && (
                  <div className="rounded-xl border border-dm-border bg-dm-bg/60 p-3">
                    <p className="mb-2 text-xs font-semibold text-dm-primary">
                      Detected Dates (click to add to pending rules):
                    </p>
                    <div className="flex flex-wrap gap-2">
                      {analysis.detected_dates.map((d) => (
                        <button
                          key={d.date_text}
                          type="button"
                          onClick={() =>
                            updatePending((p) => {
                              if (p.dateRules.some((r) => r.old_date === d.date_text)) return p;
                              return {
                                ...p,
                                dateRules: [
                                  ...p.dateRules,
                                  {
                                    rule_id: `date_${Date.now()}_${d.date_text}`,
                                    old_date: d.date_text,
                                    new_date: '',
                                    ambiguous: d.ambiguous,
                                    confirmed: !d.ambiguous,
                                  },
                                ],
                              };
                            })
                          }
                          className={`rounded-full border px-3 py-1 font-mono text-[11px] ${
                            d.ambiguous
                              ? 'border-dm-warning/40 bg-dm-warning/10 text-dm-warning'
                              : 'border-dm-border bg-dm-card text-dm-primary hover:border-dm-accent'
                          }`}
                        >
                          + {d.date_text} ({d.count}×){d.ambiguous ? ' ⚠' : ''}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {pending.dateRules.map((dr) => {
                  const oldTrim = dr.old_date.trim();
                  const oldErr = /^\d{2}\/\d{2}\/\d{4}$/.test(oldTrim)
                    ? validateDmyDate(oldTrim)
                    : null;
                  const newErr = dr.new_date.trim() ? validateDmyDate(dr.new_date) : null;
                  return (
                    <div
                      key={dr.rule_id}
                      className="grid gap-3 rounded-xl border border-dm-border bg-dm-secondary/50 p-3 md:grid-cols-[1fr_1fr_auto] md:items-start"
                    >
                      <div>
                        <label className="mb-1 block text-xs text-dm-muted">Existing date</label>
                        <DateInput
                          value={dr.old_date}
                          onChange={(val) =>
                            updatePending((p) => ({
                              ...p,
                              dateRules: p.dateRules.map((x) =>
                                x.rule_id === dr.rule_id ? { ...x, old_date: val } : x,
                              ),
                            }))
                          }
                          placeholder="DD/MM/YYYY"
                          ariaLabel="Existing date"
                          allowTextual
                          validationError={oldErr}
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs text-dm-muted">
                          Replacement date (preserves format)
                        </label>
                        <DateInput
                          value={dr.new_date}
                          onChange={(val) =>
                            updatePending((p) => ({
                              ...p,
                              dateRules: p.dateRules.map((x) =>
                                x.rule_id === dr.rule_id ? { ...x, new_date: val } : x,
                              ),
                            }))
                          }
                          placeholder="DD/MM/YYYY"
                          ariaLabel="Replacement date"
                          validationError={newErr}
                        />
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          updatePending((p) => ({
                            ...p,
                            dateRules: p.dateRules.filter((x) => x.rule_id !== dr.rule_id),
                          }))
                        }
                        aria-label="Remove date rule"
                        className="mt-5 h-9 rounded-lg border border-dm-border bg-dm-card px-3 text-dm-muted hover:text-dm-error"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                      {dr.ambiguous && (
                        <label className="inline-flex items-center gap-1.5 text-xs text-dm-warning md:col-span-3">
                          <input
                            type="checkbox"
                            checked={dr.confirmed}
                            onChange={(e) =>
                              updatePending((p) => ({
                                ...p,
                                dateRules: p.dateRules.map((x) =>
                                  x.rule_id === dr.rule_id
                                    ? { ...x, confirmed: e.target.checked }
                                    : x,
                                ),
                              }))
                            }
                            className="accent-dm-warning"
                          />
                          Confirm ambiguous date format (DD/MM vs MM/DD)
                        </label>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {activeTab === 'pages' && (
              <div className="space-y-4">
                <label className="inline-flex items-center gap-2 text-sm font-semibold text-dm-primary">
                  <input
                    type="checkbox"
                    checked={pending.pageNumbers.enabled}
                    onChange={(e) =>
                      updatePending((p) => ({
                        ...p,
                        pageNumbers: { ...p.pageNumbers, enabled: e.target.checked },
                      }))
                    }
                    className="accent-dm-accent"
                  />
                  Enable Page Number Modification in this export
                </label>

                {pending.pageNumbers.enabled && (
                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                    <div>
                      <label className="mb-1 block text-xs text-dm-muted">Action</label>
                      <select
                        value={pending.pageNumbers.mode}
                        onChange={(e) =>
                          updatePending((p) => ({
                            ...p,
                            pageNumbers: {
                              ...p.pageNumbers,
                              mode: e.target.value as PageNumState['mode'],
                            },
                          }))
                        }
                        className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                      >
                        <option value="add">Add</option>
                        <option value="replace">Replace existing</option>
                        <option value="restart">Restart</option>
                        <option value="remove">Remove</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs text-dm-muted">Format</label>
                      <select
                        value={pending.pageNumbers.fmt}
                        onChange={(e) =>
                          updatePending((p) => ({
                            ...p,
                            pageNumbers: {
                              ...p.pageNumbers,
                              fmt: e.target.value as PageNumState['fmt'],
                            },
                          }))
                        }
                        className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                      >
                        <option value="numeric">1, 2, 3</option>
                        <option value="roman_lower">i, ii, iii</option>
                        <option value="roman_upper">I, II, III</option>
                        <option value="page_x_of_y">Page 1 of N</option>
                        <option value="x_of_y">1 / N</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs text-dm-muted">Start #</label>
                      <input
                        type="number"
                        min={1}
                        value={pending.pageNumbers.start_number}
                        onChange={(e) =>
                          updatePending((p) => ({
                            ...p,
                            pageNumbers: {
                              ...p.pageNumbers,
                              start_number: Math.max(1, Number(e.target.value) || 1),
                            },
                          }))
                        }
                        className="w-full rounded-lg border border-dm-border bg-dm-bg px-3 py-2 text-sm text-dm-primary"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs text-dm-muted">Position / Align</label>
                      <div className="flex gap-2">
                        <select
                          value={pending.pageNumbers.position}
                          onChange={(e) =>
                            updatePending((p) => ({
                              ...p,
                              pageNumbers: {
                                ...p.pageNumbers,
                                position: e.target.value as PageNumState['position'],
                              },
                            }))
                          }
                          className="w-1/2 rounded-lg border border-dm-border bg-dm-bg px-2 py-2 text-xs text-dm-primary"
                        >
                          <option value="footer">Footer</option>
                          <option value="header">Header</option>
                        </select>
                        <select
                          value={pending.pageNumbers.alignment}
                          onChange={(e) =>
                            updatePending((p) => ({
                              ...p,
                              pageNumbers: {
                                ...p.pageNumbers,
                                alignment: e.target.value as PageNumState['alignment'],
                              },
                            }))
                          }
                          className="w-1/2 rounded-lg border border-dm-border bg-dm-bg px-2 py-2 text-xs text-dm-primary"
                        >
                          <option value="left">Left</option>
                          <option value="center">Center</option>
                          <option value="right">Right</option>
                        </select>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Shared Primary Action Row */}
            <div className="flex flex-wrap gap-3 border-t border-dm-border pt-4">
              <button
                type="button"
                disabled={analyzing}
                onClick={() => void handleAnalyzeAll()}
                className="inline-flex items-center gap-2 rounded-xl border border-dm-accent bg-dm-accent/15 px-5 py-2.5 text-sm font-semibold text-dm-accent hover:bg-dm-accent hover:text-white"
              >
                <Search className="h-4 w-4" />
                {analyzing ? 'Analyzing all…' : 'Analyze All Changes'}
              </button>
              <button
                type="button"
                disabled={Boolean(isRunning) || totalPendingOps === 0}
                onClick={() => void handleApplyAll()}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-2.5 text-sm font-semibold text-white shadow-soft disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
                Apply All Changes ({totalPendingOps})
              </button>
            </div>
          </section>

          {error && (
            <div
              role="alert"
              className="rounded-xl border border-dm-error/40 bg-dm-error/10 px-4 py-3 text-sm text-dm-error"
            >
              {error}
            </div>
          )}

          {/* Unified Analysis & Match Review */}
          {analysis && (
            <section className="space-y-3 rounded-2xl border border-dm-border bg-dm-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-dm-primary">Unified Change Review</h2>
                <span className="font-mono text-xs text-dm-muted">
                  Expected output: {analysis.expected_output_format.toUpperCase()}
                  {analysis.requires_conversion ? ' (converted from .DOC)' : ' (native)'}
                </span>
              </div>

              {analysis.conflicts.map((c, i) => (
                <div
                  key={i}
                  className="flex items-start gap-2 rounded-xl border border-dm-error/40 bg-dm-error/10 p-3 text-xs text-dm-error"
                >
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>Conflict: {c}</span>
                </div>
              ))}
              {analysis.warnings.map((w, i) => (
                <div
                  key={i}
                  className="flex items-start gap-2 rounded-xl border border-dm-warning/40 bg-dm-warning/10 p-3 text-xs text-dm-warning"
                >
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{w}</span>
                </div>
              ))}

              {analysis.text_and_date_analysis &&
                analysis.text_and_date_analysis.matches.length > 0 && (
                  <div className="max-h-64 space-y-1.5 overflow-y-auto pr-1">
                    {analysis.text_and_date_analysis.matches.map((m) => {
                      const excluded = excludedIds.has(m.match_id) || m.safety === 'skipped';
                      return (
                        <label
                          key={m.match_id}
                          className="flex cursor-pointer items-center gap-2 rounded-lg border border-dm-border bg-dm-secondary/50 px-3 py-2 text-xs"
                        >
                          <input
                            type="checkbox"
                            checked={!excluded}
                            disabled={m.safety === 'skipped'}
                            onChange={() =>
                              setExcludedIds((prev) => {
                                const next = new Set(prev);
                                if (next.has(m.match_id)) next.delete(m.match_id);
                                else next.add(m.match_id);
                                return next;
                              })
                            }
                            className="accent-dm-accent"
                          />
                          <span className="font-mono text-dm-muted">
                            {m.location ?? `p.${m.page}`}
                          </span>
                          <span className="line-through text-dm-error">{m.matched_text}</span>
                          <span>→</span>
                          <span className="font-semibold text-dm-success">{m.replace_text}</span>
                          {m.safety === 'safe' && (
                            <CheckCircle2 className="h-3.5 w-3.5 text-dm-success" />
                          )}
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
              onPreview={(url) => setPreviewUrl(url)}
              onReset={resetAll}
              stats={[
                {
                  label: 'Text & Dates',
                  value: String(
                    (job.metadata.operations as Record<string, number>)?.text_and_dates_replaced ??
                      0,
                  ),
                },
                {
                  label: 'Page # Added',
                  value: String(
                    (job.metadata.operations as Record<string, number>)?.page_numbers_added ?? 0,
                  ),
                },
                {
                  label: 'Output Format',
                  value: String(job.metadata.output_format ?? '').toUpperCase() || '—',
                },
                {
                  label: 'Output Size',
                  value: formatBytes(Number(job.metadata.output_size_bytes ?? 0)),
                },
              ]}
            />
          )}

          <LivePreview
            url={getDocumentPreviewPdfUrl(doc.document_id)}
            compareUrl={previewUrl ?? undefined}
            title="Smart Replace Unified Preview"
          />
        </>
      )}
    </ToolPageShell>
  );
}
