import { Link, useParams } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, CheckCircle2, Clock, Info } from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolIcon } from '../../components/common/ToolIcon';
import { useBackendStatus } from '../../hooks/useBackendStatus';

export default function ToolStatusPage() {
  const { toolId } = useParams<{ toolId: string }>();
  const tool = TOOLS.find((item) => item.id === toolId);
  const status = useBackendStatus();

  if (!tool) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-20 text-center">
        <h1 className="text-2xl font-bold text-dm-primary">Tool Not Found</h1>
        <p className="mt-2 text-sm text-dm-muted">
          The requested tool route does not exist in the DocMorph catalog.
        </p>
        <Link
          to="/"
          className="mt-6 inline-flex items-center gap-2 rounded-xl bg-dm-accent px-5 py-2.5 text-sm font-semibold text-white"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Home
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8">
      <Link
        to="/#tools"
        className="inline-flex items-center gap-2 text-sm font-medium text-dm-muted transition hover:text-dm-accent"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to All Tools
      </Link>

      <div className="mt-6 rounded-3xl border border-dm-border bg-dm-card p-6 sm:p-8">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-start gap-4">
            <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-dm-accent/20 to-dm-violet/20 text-dm-accent ring-1 ring-dm-accent/30">
              <ToolIcon name={tool.iconName} className="h-7 w-7" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-dm-primary sm:text-3xl">
                {tool.name}
              </h1>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {tool.formats.map((fmt) => (
                  <span
                    key={fmt}
                    className="rounded-md border border-dm-border bg-dm-bg px-2 py-0.5 font-mono text-xs text-dm-muted"
                  >
                    {fmt}
                  </span>
                ))}
              </div>
            </div>
          </div>

          <span className="inline-flex w-fit items-center gap-1.5 rounded-full border border-dm-warning/35 bg-dm-warning/10 px-3 py-1.5 text-xs font-semibold text-dm-warning">
            <Clock className="h-3.5 w-3.5" aria-hidden="true" />
            Planned — Phase {tool.phase}
          </span>
        </div>

        <p className="mt-6 text-sm leading-relaxed text-dm-muted sm:text-base">
          {tool.detailedDescription}
        </p>

        <div className="mt-6 rounded-2xl border border-dm-accent/30 bg-dm-accent/10 p-4 text-sm text-dm-primary">
          <div className="flex items-start gap-3">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-dm-accent" aria-hidden="true" />
            <p className="leading-relaxed">
              <strong>Phase 1 status:</strong> This tool is intentionally not active yet. DocMorph
              does not ship mock uploads, simulated progress, or fake conversions. Implementation
              begins once Phase {tool.phase} is approved.
            </p>
          </div>
        </div>

        <div className="mt-8">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-dm-primary">
            Planned Capabilities
          </h2>
          <ul className="mt-3 space-y-2.5">
            {tool.highlights.map((point) => (
              <li key={point} className="flex items-start gap-2.5 text-sm text-dm-muted">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-dm-accent" aria-hidden="true" />
                <span>{point}</span>
              </li>
            ))}
          </ul>
        </div>

        {tool.optionalDeps && tool.optionalDeps.length > 0 && (
          <div className="mt-8 border-t border-dm-border pt-6">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-dm-primary">
              Optional System Dependencies (Live Check)
            </h2>
            <div className="mt-3 space-y-2.5">
              {tool.optionalDeps.map((depKey) => {
                const dep = status.capabilities?.dependencies.external[depKey];
                const ready = Boolean(dep?.available);
                return (
                  <div
                    key={depKey}
                    className="flex flex-col gap-1 rounded-xl border border-dm-border bg-dm-secondary/60 p-3.5 text-sm sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="flex items-center gap-2">
                      {ready ? (
                        <CheckCircle2 className="h-4 w-4 text-dm-success" />
                      ) : (
                        <AlertTriangle className="h-4 w-4 text-dm-warning" />
                      )}
                      <span className="font-medium capitalize text-dm-primary">{depKey}</span>
                    </div>
                    <span className="text-xs text-dm-muted">
                      {status.loading
                        ? 'Checking…'
                        : !status.online
                          ? 'Start backend to check'
                          : ready
                            ? 'Detected on this system'
                            : 'Not installed yet (requested in Phase 3)'}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
