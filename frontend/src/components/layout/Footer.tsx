import { Link } from 'react-router-dom';
import { Github } from 'lucide-react';
import { DocMorphLogo } from '../branding/DocMorphLogo';
import { TOOLS } from '../../data/tools';
import { useDeploymentInfo } from '../../hooks/useDeploymentInfo';

export function Footer() {
  const deployment = useDeploymentInfo();
  const featuredTools = TOOLS.slice(0, 6);
  const moreTools = TOOLS.slice(6);
  const sourceHref = deployment.sourceUrl;

  return (
    <footer className="border-t border-dm-border bg-dm-secondary/60">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid gap-10 md:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-4">
            <DocMorphLogo />
            <p className="text-sm font-medium text-dm-primary">Transform. Simplify. Empower.</p>
            <p className="text-sm leading-relaxed text-dm-muted">
              Free, open-source, privacy-focused document-processing toolkit built for self-hosted
              local or temporary cloud workflows without subscriptions or paid APIs.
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
                <a
                  href={sourceHref}
                  target="_blank"
                  rel="noreferrer"
                  className="font-medium text-dm-primary underline-offset-4 transition hover:text-dm-accent hover:underline"
                >
                  Source Code (AGPL-3.0)
                </a>
              </li>
              <li>License: AGPL-3.0-or-later</li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-center justify-between gap-3 border-t border-dm-border pt-6 text-xs text-dm-muted sm:flex-row">
          <p>© {new Date().getFullYear()} DocMorph Contributors. Open-source under AGPL-3.0-or-later.</p>
          <p className="font-mono">v1.0.0 · All 12 Tools Live</p>
        </div>
      </div>
    </footer>
  );
}
