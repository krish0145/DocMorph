import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, CheckCircle2 } from 'lucide-react';
import type { ToolDefinition } from '../../data/tools';
import { ToolIcon } from '../common/ToolIcon';
import { formatBytes } from '../../services/api';

interface ToolPageShellProps {
  tool: ToolDefinition;
  maxFileBytes?: number;
  children: ReactNode;
}

export function ToolPageShell({
  tool,
  maxFileBytes = 500 * 1024 * 1024,
  children,
}: ToolPageShellProps) {
  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10 lg:px-8">
      <Link
        to="/#tools"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-dm-muted transition hover:text-dm-accent"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Back to All Tools
      </Link>

      <header className="mt-4 flex flex-col gap-4 border-b border-dm-border pb-6 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-4">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-dm-accent/20 to-dm-violet/20 text-dm-accent ring-1 ring-dm-accent/30">
            <ToolIcon name={tool.iconName} className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-dm-primary sm:text-3xl">
              {tool.name}
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-dm-muted">{tool.shortDescription}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-dm-success/35 bg-dm-success/10 px-3 py-1 text-xs font-semibold text-dm-success">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            Available
          </span>
          <span className="rounded-full border border-dm-border bg-dm-secondary px-3 py-1 font-mono text-[11px] text-dm-muted">
            {tool.formats.join(' · ')} · Max {formatBytes(maxFileBytes)}
          </span>
        </div>
      </header>

      <div className="mt-6 space-y-6">{children}</div>
    </div>
  );
}
