import { CheckCircle2, Cpu, Layers, Shield, XCircle } from 'lucide-react';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { formatBytes } from '../../services/api';

export default function AboutPage() {
  const status = useBackendStatus();
  const packages = status.capabilities?.dependencies.python_packages ?? {};
  const external = status.capabilities?.dependencies.external ?? {};

  return (
    <div className="mx-auto max-w-5xl px-4 py-12 sm:px-6 lg:px-8">
      <div className="max-w-3xl">
        <h1 className="text-3xl font-bold tracking-tight text-dm-primary sm:text-4xl">
          About DocMorph
        </h1>
        <p className="mt-3 text-base leading-relaxed text-dm-muted">
          DocMorph (<strong>Transform. Simplify. Empower.</strong>) is an open-source, privacy-focused
          document-processing toolkit designed for local or self-hosted workflows without
          subscriptions, user accounts, or paid APIs. Licensed under{' '}
          <strong>AGPL-3.0-or-later</strong> to stay compliant with PyMuPDF and optional
          Ghostscript (
          <a
            href={status.capabilities?.source_url || 'https://github.com/krish0145/DocMorph'}
            target="_blank"
            rel="noreferrer"
            className="text-dm-accent underline"
          >
            Corresponding Source
          </a>
          ).
        </p>
      </div>

      <div className="mt-10 grid gap-5 md:grid-cols-3">
        {[
          {
            icon: Cpu,
            title: 'Python + FastAPI Engine',
            desc: 'Modular local backend with bounded workers, chunked uploads, and real validation.',
          },
          {
            icon: Layers,
            title: 'Modern React Interface',
            desc: 'TypeScript, Vite, Tailwind CSS, local Inter font, and accessible dark/light themes.',
          },
          {
            icon: Shield,
            title: 'Honest Scope',
            desc: 'No direct visual PDF editor, no trackers, no AI fluff, and no mocked processing.',
          },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.title} className="rounded-2xl border border-dm-border bg-dm-card p-5">
              <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-xl bg-dm-accent/15 text-dm-accent">
                <Icon className="h-5 w-5" aria-hidden="true" />
              </div>
              <h2 className="font-semibold text-dm-primary">{card.title}</h2>
              <p className="mt-1.5 text-sm text-dm-muted">{card.desc}</p>
            </div>
          );
        })}
      </div>

      <section className="mt-10 rounded-2xl border border-dm-border bg-dm-card p-6">
        <h2 className="text-lg font-semibold text-dm-primary">Live Backend Capabilities</h2>
        {!status.online ? (
          <p className="mt-2 text-sm text-dm-muted">
            {status.loading
              ? 'Loading backend capabilities…'
              : 'Backend is currently offline. Start FastAPI on port 8000 to inspect live limits and detected libraries.'}
          </p>
        ) : (
          <div className="mt-5 space-y-6">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-dm-border bg-dm-secondary/60 p-3.5">
                <p className="text-xs text-dm-muted">Max File Size</p>
                <p className="mt-1 font-mono text-sm font-semibold text-dm-primary">
                  {formatBytes(status.capabilities!.limits.max_file_size_bytes)}
                </p>
              </div>
              <div className="rounded-xl border border-dm-border bg-dm-secondary/60 p-3.5">
                <p className="text-xs text-dm-muted">Max Combined Upload</p>
                <p className="mt-1 font-mono text-sm font-semibold text-dm-primary">
                  {formatBytes(status.capabilities!.limits.max_combined_upload_bytes)}
                </p>
              </div>
              <div className="rounded-xl border border-dm-border bg-dm-secondary/60 p-3.5">
                <p className="text-xs text-dm-muted">Max PDF Pages</p>
                <p className="mt-1 font-mono text-sm font-semibold text-dm-primary">
                  {status.capabilities!.limits.max_pdf_pages.toLocaleString()}
                </p>
              </div>
              <div className="rounded-xl border border-dm-border bg-dm-secondary/60 p-3.5">
                <p className="text-xs text-dm-muted">Daily Usage</p>
                <p className="mt-1 font-mono text-sm font-semibold text-dm-success capitalize">
                  {status.capabilities!.limits.daily_usage_limit}
                </p>
              </div>
            </div>

            <div className="grid gap-6 md:grid-cols-2">
              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-dm-muted">
                  Python Libraries
                </h3>
                <ul className="space-y-1.5 text-sm">
                  {Object.entries(packages).map(([name, info]) => (
                    <li
                      key={name}
                      className="flex items-center justify-between rounded-lg border border-dm-border bg-dm-bg/60 px-3 py-2"
                    >
                      <span className="font-mono text-xs text-dm-primary">{name}</span>
                      <span className="inline-flex items-center gap-1.5 text-xs">
                        {info.available ? (
                          <>
                            <CheckCircle2 className="h-3.5 w-3.5 text-dm-success" />
                            <span className="font-mono text-dm-muted">{info.version}</span>
                          </>
                        ) : (
                          <>
                            <XCircle className="h-3.5 w-3.5 text-dm-muted" />
                            <span className="text-dm-muted">Not installed</span>
                          </>
                        )}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>

              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-dm-muted">
                  Optional External Binaries
                </h3>
                <ul className="space-y-1.5 text-sm">
                  {Object.entries(external).map(([name, info]) => (
                    <li
                      key={name}
                      className="rounded-lg border border-dm-border bg-dm-bg/60 px-3 py-2"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold capitalize text-dm-primary">
                          {name}
                        </span>
                        <span
                          className={`text-xs font-medium ${
                            info.available ? 'text-dm-success' : 'text-dm-warning'
                          }`}
                        >
                          {info.available ? 'Detected' : 'Not installed'}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-dm-muted">
                        {info.required_for.join(' · ')}
                      </p>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
