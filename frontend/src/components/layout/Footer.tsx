import { Link } from 'react-router-dom';
import { Github } from 'lucide-react';
import { DocMorphLogo } from '../branding/DocMorphLogo';
import { TOOLS } from '../../data/tools';
import { GITHUB_URL } from '../../services/api';

export function Footer() {
  const featuredTools = TOOLS.slice(0, 6);
  const moreTools = TOOLS.slice(6);

  return (
    <footer className="border-t border-dm-border bg-dm-secondary/60">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid gap-10 md:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-4">
            <DocMorphLogo />
            <p className="text-sm font-medium text-dm-primary">Transform. Simplify. Empower.</p>
            <p className="text-sm leading-relaxed text-dm-muted">
              Free, open-source, privacy-focused document-processing toolkit built for local-first
              workflows without subscriptions or paid APIs.
            </p>
          </div>

          <div>
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-dm-primary">
              Core Tools
            </h2>
            <ul className="space-y-2 text-sm text-dm-muted">
              {featuredTools.map((tool) => (
                <li key={tool.id}>
                  <Link
                    to={`/tools/${tool.id}`}
                    className="transition hover:text-dm-accent"
                  >
                    {tool.name}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-dm-primary">
              More Tools
            </h2>
            <ul className="space-y-2 text-sm text-dm-muted">
              {moreTools.map((tool) => (
                <li key={tool.id}>
                  <Link
                    to={`/tools/${tool.id}`}
                    className="transition hover:text-dm-accent"
                  >
                    {tool.name}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-dm-primary">
              Project
            </h2>
            <ul className="space-y-2 text-sm text-dm-muted">
              <li>
                <Link to="/about" className="transition hover:text-dm-accent">
                  About DocMorph
                </Link>
              </li>
              <li>
                <Link to="/privacy" className="transition hover:text-dm-accent">
                  Privacy &amp; Security
                </Link>
              </li>
              <li className="inline-flex items-center gap-1.5">
                <Github className="h-3.5 w-3.5" aria-hidden="true" />
                {GITHUB_URL ? (
                  <a
                    href={GITHUB_URL}
                    target="_blank"
                    rel="noreferrer"
                    className="transition hover:text-dm-accent"
                  >
                    GitHub Repository
                  </a>
                ) : (
                  <span title="Configure VITE_GITHUB_URL once repository is published">
                    GitHub (Pending Repo)
                  </span>
                )}
              </li>
              <li>License: AGPL-3.0-or-later</li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-center justify-between gap-3 border-t border-dm-border pt-6 text-xs text-dm-muted sm:flex-row">
          <p>© {new Date().getFullYear()} DocMorph Contributors. Open-source under AGPL-3.0-or-later.</p>
          <p className="font-mono">v0.3.0-beta.1 · Phase 3B Universal Docs</p>
        </div>
      </div>
    </footer>
  );
}
