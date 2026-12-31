import { useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import {
  ArrowDown,
  FileStack,
  HardDrive,
  Infinity as InfinityIcon,
  Lock,
  Search,
  ShieldCheck,
  Sparkles,
  Wallet,
} from 'lucide-react';
import { TOOL_CATEGORIES, TOOLS, type ToolCategoryId } from '../../data/tools';
import { formatBytes } from '../../services/api';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { useDeploymentInfo } from '../../hooks/useDeploymentInfo';
import { HeroVisual } from '../../components/home/HeroVisual';
import { BackendStatusStrip } from '../../components/home/BackendStatusStrip';
import { ToolCard } from '../../components/home/ToolCard';

const BENEFITS = [
  {
    icon: Wallet,
    title: 'Free to Use',
    description: 'Zero subscriptions, zero paywalls, zero watermarks added against your will.',
  },
  {
    icon: Lock,
    title: 'No Account Required',
    description: 'Open DocMorph and work immediately with no signup, login, or tracking.',
  },
  {
    icon: ShieldCheck,
    title: 'Local-First Processing',
    description: 'When run locally, documents stay on your machine with isolated temp cleanup.',
  },
  {
    icon: HardDrive,
    title: 'Large-File Architecture',
    description: 'Designed around chunked streaming uploads, bounded workers, and 500 MB target limits.',
  },
  {
    icon: FileStack,
    title: 'Multi-Format Support',
    description: 'Built for PDF, DOCX, TXT, PNG, JPG, TIFF, WEBP, and ZIP outputs.',
  },
  {
    icon: InfinityIcon,
    title: 'No Paid APIs',
    description: 'Powered strictly by open-source Python, PDF.js, Tesseract, and LibreOffice engines.',
  },
];

const STEPS = [
  { num: '01', title: 'Choose a tool', text: 'Pick from 12 focused document utilities.' },
  { num: '02', title: 'Upload your document', text: 'Drag and drop files with validation and limits.' },
  { num: '03', title: 'Configure and process', text: 'Tune settings and monitor real progress.' },
  { num: '04', title: 'Preview and download', text: 'Inspect outputs locally and export cleanly.' },
];

export default function HomePage() {
  const status = useBackendStatus();
  const deployment = useDeploymentInfo();
  const isCloud = status.capabilities?.deployment_mode === 'cloud' || deployment.isCloud;
  const ttlMinutes = Math.max(
    1,
    Math.round(((status.capabilities?.limits.output_ttl_seconds ?? deployment.limits?.output_ttl_seconds) ?? 900) / 60),
  );
  const [query, setQuery] = useState('');
  const [activeCategory, setActiveCategory] = useState<ToolCategoryId | 'all'>('all');

  const availableSet = useMemo(() => {
    const list = status.capabilities?.tools ?? [];
    return new Set(list.filter((t) => t.available).map((t) => t.id));
  }, [status.capabilities]);

  const filteredTools = useMemo(() => {
    const q = query.trim().toLowerCase();
    return TOOLS.filter((tool) => {
      if (activeCategory !== 'all' && tool.category !== activeCategory) return false;
      if (!q) return true;
      return (
        tool.name.toLowerCase().includes(q) ||
        tool.shortDescription.toLowerCase().includes(q) ||
        tool.formats.some((fmt) => fmt.toLowerCase().includes(q))
      );
    });
  }, [activeCategory, query]);

  const groupedTools = useMemo(() => {
    const categories = TOOL_CATEGORIES.filter((c) => c.id !== 'all') as Array<{
      id: ToolCategoryId;
      label: string;
    }>;
    return categories
      .map((cat) => ({
        ...cat,
        items: filteredTools.filter((t) => t.category === cat.id),
      }))
      .filter((group) => group.items.length > 0);
  }, [filteredTools]);

  return (
    <div>
      {/* Hero */}
      <section className="relative overflow-hidden border-b border-dm-border/70">
        <div className="dm-grid-bg pointer-events-none absolute inset-0 opacity-70" />
        <div className="pointer-events-none absolute left-1/2 top-0 h-[420px] w-[720px] -translate-x-1/2 rounded-full bg-dm-accent/10 blur-[120px]" />

        <div className="relative mx-auto max-w-7xl px-4 pb-16 pt-14 sm:px-6 md:pb-24 md:pt-20 lg:px-8">
          <div className="grid items-center gap-12 lg:grid-cols-12">
            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45 }}
              className="lg:col-span-7"
            >
              <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-dm-accent/30 bg-dm-accent/10 px-3.5 py-1.5 text-xs font-semibold text-dm-accent">
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                {isCloud
                  ? `All 12 Tools Live · Hosted Demo (${ttlMinutes}m TTL) · AGPL-3.0`
                  : 'All 12 Tools Live · Local-First · Open Source (AGPL-3.0)'}
              </div>

              <h1 className="text-4xl font-extrabold tracking-tight text-dm-primary sm:text-5xl lg:text-[3.5rem] lg:leading-[1.08]">
                Your Documents.{' '}
                <span className="dm-gradient-text">Unlimited Possibilities.</span>
              </h1>

              <p className="mt-5 max-w-2xl text-base leading-relaxed text-dm-muted sm:text-lg">
                Transform, convert, extract and organize your documents with a powerful, free and
                privacy-focused toolkit.
              </p>

              <p className="mt-2 text-sm font-medium text-dm-primary/90">
                Transform. Simplify. Empower.
              </p>

              <div className="mt-8 flex flex-col gap-3 sm:flex-row">
                <a
                  href="#tools"
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-dm-accent to-dm-violet px-6 py-3.5 text-sm font-semibold text-white shadow-soft transition hover:opacity-95"
                >
                  Explore Tools
                  <ArrowDown className="h-4 w-4" aria-hidden="true" />
                </a>
                <a
                  href="#how-it-works"
                  className="inline-flex items-center justify-center gap-2 rounded-xl border border-dm-border bg-dm-card px-6 py-3.5 text-sm font-semibold text-dm-primary transition hover:border-dm-accent/50 hover:bg-dm-secondary"
                >
                  How It Works
                </a>
              </div>
            </motion.div>

            <motion.div
              initial={{ opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.1 }}
              className="lg:col-span-5"
            >
              <HeroVisual />
            </motion.div>
          </div>

          <div className="mt-12">
            <BackendStatusStrip status={status} />
          </div>
        </div>
      </section>

      {/* Tools Catalog */}
      <section id="tools" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <h2 className="text-2xl font-bold tracking-tight text-dm-primary sm:text-3xl">
              12 Focused Document Tools
            </h2>
            <p className="mt-2 max-w-2xl text-sm text-dm-muted sm:text-base">
              {isCloud
                ? `All 12 document tools are live with real backend processing, universal PDF/DOCX/DOC support, and temporary hosted processing (${ttlMinutes}-minute auto-delete).`
                : 'All 12 document tools are live locally with real backend processing, universal PDF/DOCX/DOC support, and zero cloud uploads.'}
            </p>
          </div>

          <div className="relative w-full lg:max-w-xs">
            <Search
              className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-dm-muted"
              aria-hidden="true"
            />
            <label htmlFor="tool-search" className="sr-only">
              Search tools
            </label>
            <input
              id="tool-search"
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search tools or formats (PDF, OCR)…"
              className="w-full rounded-xl border border-dm-border bg-dm-card py-2.5 pl-10 pr-4 text-sm text-dm-primary placeholder:text-dm-muted focus:border-dm-accent focus:outline-none focus:ring-2 focus:ring-dm-accent/25"
            />
          </div>
        </div>

        {/* Category Filter */}
        <div
          role="group"
          aria-label="Filter tools by category"
          className="mt-6 flex flex-wrap gap-2"
        >
          {TOOL_CATEGORIES.map((cat) => {
            const active = activeCategory === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                onClick={() => setActiveCategory(cat.id)}
                className={`rounded-full border px-4 py-1.5 text-xs font-semibold transition sm:text-sm ${
                  active
                    ? 'border-dm-accent bg-dm-accent text-white'
                    : 'border-dm-border bg-dm-card text-dm-muted hover:border-dm-accent/40 hover:text-dm-primary'
                }`}
              >
                {cat.label}
              </button>
            );
          })}
        </div>

        {groupedTools.length === 0 ? (
          <div className="mt-12 rounded-2xl border border-dashed border-dm-border bg-dm-card p-10 text-center">
            <p className="text-sm font-medium text-dm-primary">
              No tools match “{query}”.
            </p>
            <button
              type="button"
              onClick={() => {
                setQuery('');
                setActiveCategory('all');
              }}
              className="mt-3 text-sm font-semibold text-dm-accent hover:underline"
            >
              Reset search and filters
            </button>
          </div>
        ) : (
          <div className="mt-10 space-y-12">
            {groupedTools.map((group) => (
              <div key={group.id}>
                <h3 className="mb-4 text-sm font-semibold uppercase tracking-wider text-dm-accent">
                  {group.label}
                </h3>
                <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
                  {group.items.map((tool) => (
                    <ToolCard
                      key={tool.id}
                      tool={tool}
                      available={availableSet.has(tool.id)}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Benefits */}
      <section className="border-y border-dm-border/70 bg-dm-secondary/40">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <h2 className="text-2xl font-bold tracking-tight text-dm-primary sm:text-3xl">
              Built for Real Privacy &amp; Practicality
            </h2>
            <p className="mt-2 text-sm text-dm-muted sm:text-base">
              No fabricated counters, ratings, or testimonials — just verifiable engineering goals.
            </p>
          </div>

          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {BENEFITS.map((item) => {
              const Icon = item.icon;
              let title = item.title;
              let description = item.description;
              if (item.title === 'Local-First Processing' && isCloud) {
                title = 'Temporary Cloud Processing';
                description = `Files are processed temporarily on this hosted server and auto-deleted after ${ttlMinutes} minutes. Run locally for offline privacy.`;
              } else if (item.title === 'Large-File Architecture' && status.capabilities) {
                const maxFile = formatBytes(status.capabilities.limits.max_file_size_bytes);
                title = isCloud ? 'Bounded Cloud Resources' : item.title;
                description = isCloud
                  ? `Chunked streaming uploads with provisional ${maxFile}/file, ${status.capabilities.limits.max_pdf_pages}-page, and single-worker safety caps.`
                  : `Designed around chunked streaming uploads, bounded workers, and ${maxFile} target limits.`;
              }
              return (
                <div
                  key={item.title}
                  className="rounded-2xl border border-dm-border bg-dm-card p-6"
                >
                  <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl bg-dm-accent/15 text-dm-accent">
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </div>
                  <h3 className="text-base font-semibold text-dm-primary">{title}</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-dm-muted">{description}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <h2 className="text-2xl font-bold tracking-tight text-dm-primary sm:text-3xl">
            How It Works
          </h2>
          <p className="mt-2 text-sm text-dm-muted sm:text-base">
            Every tool follows a clean, predictable four-step workflow.
          </p>
        </div>

        <ol className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((step) => (
            <li
              key={step.num}
              className="rounded-2xl border border-dm-border bg-dm-card p-6"
            >
              <span className="font-mono text-2xl font-bold dm-gradient-text">{step.num}</span>
              <h3 className="mt-3 text-base font-semibold text-dm-primary">{step.title}</h3>
              <p className="mt-1.5 text-sm text-dm-muted">{step.text}</p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
