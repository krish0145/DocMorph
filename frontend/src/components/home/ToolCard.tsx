import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Clock } from 'lucide-react';
import type { ToolDefinition } from '../../data/tools';
import { ToolIcon } from '../common/ToolIcon';

export function ToolCard({
  tool,
  available = false,
}: {
  tool: ToolDefinition;
  available?: boolean;
}) {
  return (
    <article className="group flex h-full flex-col rounded-2xl border border-dm-border bg-dm-card p-5 transition duration-200 hover:-translate-y-0.5 hover:border-dm-accent/50 hover:shadow-glow">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-dm-accent/15 to-dm-violet/15 text-dm-accent ring-1 ring-dm-accent/20 transition group-hover:scale-105">
          <ToolIcon name={tool.iconName} className="h-5 w-5" />
        </div>
        {available ? (
          <span className="inline-flex items-center gap-1 rounded-full border border-dm-success/35 bg-dm-success/10 px-2.5 py-1 text-[11px] font-semibold text-dm-success">
            <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
            Available
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 rounded-full border border-dm-border bg-dm-secondary px-2.5 py-1 text-[11px] font-medium text-dm-muted">
            <Clock className="h-3 w-3 text-dm-warning" aria-hidden="true" />
            Phase {tool.phase}
          </span>
        )}
      </div>

      <h3 className="text-base font-semibold text-dm-primary">{tool.name}</h3>
      <p className="mt-2 flex-1 text-sm leading-relaxed text-dm-muted">{tool.shortDescription}</p>

      <div className="mt-4 flex flex-wrap gap-1.5">
        {tool.formats.map((fmt) => (
          <span
            key={fmt}
            className="rounded-md border border-dm-border bg-dm-bg/70 px-2 py-0.5 font-mono text-[11px] text-dm-muted"
          >
            {fmt}
          </span>
        ))}
      </div>

      <Link
        to={`/tools/${tool.id}`}
        className={`mt-5 inline-flex w-full items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-medium transition ${
          available
            ? 'bg-gradient-to-r from-dm-accent to-dm-violet text-white shadow-soft hover:opacity-95'
            : 'border border-dm-border bg-dm-secondary text-dm-primary hover:border-dm-accent hover:bg-dm-accent hover:text-white'
        }`}
      >
        {available ? 'Open Tool' : 'View Spec & Status'}
        <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" aria-hidden="true" />
      </Link>
    </article>
  );
}
