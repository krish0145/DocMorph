import { useState } from 'react';
import { Link, NavLink } from 'react-router-dom';
import { Github, Menu, Moon, Sun, X } from 'lucide-react';
import { DocMorphLogo } from '../branding/DocMorphLogo';
import { useTheme } from '../../hooks/useTheme';
import { GITHUB_URL } from '../../services/api';
import { useToast } from '../common/Toast';

const NAV_ITEMS = [
  { to: '/', label: 'Home', end: true },
  { to: '/#tools', label: 'All Tools', hash: true },
  { to: '/about', label: 'About' },
  { to: '/privacy', label: 'Privacy' },
];

export function Navbar() {
  const { theme, toggleTheme } = useTheme();
  const { notify } = useToast();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleGitHubPlaceholder = () => {
    notify('GitHub repository URL is not configured yet (set VITE_GITHUB_URL).', 'info');
  };

  return (
    <header className="dm-glass sticky top-0 z-40 border-b border-dm-border/80">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <Link to="/" className="rounded-lg focus-visible:ring-2 focus-visible:ring-dm-accent">
          <DocMorphLogo />
        </Link>

        <nav aria-label="Primary" className="hidden items-center gap-1 md:flex">
          {NAV_ITEMS.map((item) =>
            item.hash ? (
              <a
                key={item.label}
                href={item.to}
                className="rounded-lg px-3.5 py-2 text-sm font-medium text-dm-muted transition hover:bg-dm-secondary hover:text-dm-primary"
              >
                {item.label}
              </a>
            ) : (
              <NavLink
                key={item.label}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `rounded-lg px-3.5 py-2 text-sm font-medium transition ${
                    isActive
                      ? 'bg-dm-accent/15 text-dm-accent'
                      : 'text-dm-muted hover:bg-dm-secondary hover:text-dm-primary'
                  }`
                }
              >
                {item.label}
              </NavLink>
            ),
          )}
        </nav>

        <div className="flex items-center gap-2">
          {GITHUB_URL ? (
            <a
              href={GITHUB_URL}
              target="_blank"
              rel="noreferrer"
              aria-label="Open DocMorph on GitHub"
              className="hidden h-9 w-9 items-center justify-center rounded-lg border border-dm-border text-dm-muted transition hover:border-dm-accent/50 hover:text-dm-primary sm:inline-flex"
            >
              <Github className="h-4 w-4" aria-hidden="true" />
            </a>
          ) : (
            <button
              type="button"
              onClick={handleGitHubPlaceholder}
              aria-label="GitHub link placeholder (not configured yet)"
              title="Set VITE_GITHUB_URL once the GitHub repository is created"
              className="hidden h-9 items-center gap-1.5 rounded-lg border border-dm-border px-2.5 text-xs font-medium text-dm-muted transition hover:border-dm-accent/40 hover:text-dm-primary sm:inline-flex"
            >
              <Github className="h-4 w-4" aria-hidden="true" />
              <span className="hidden lg:inline">GitHub</span>
            </button>
          )}

          <button
            type="button"
            onClick={toggleTheme}
            aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-dm-border text-dm-muted transition hover:border-dm-accent/50 hover:text-dm-primary"
          >
            {theme === 'dark' ? (
              <Sun className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Moon className="h-4 w-4" aria-hidden="true" />
            )}
          </button>

          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-expanded={mobileOpen}
            aria-label="Toggle navigation menu"
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-dm-border text-dm-muted transition hover:text-dm-primary md:hidden"
          >
            {mobileOpen ? (
              <X className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Menu className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <nav
          aria-label="Mobile"
          className="border-t border-dm-border bg-dm-bg px-4 pb-4 pt-2 md:hidden"
        >
          <div className="flex flex-col gap-1">
            {NAV_ITEMS.map((item) =>
              item.hash ? (
                <a
                  key={item.label}
                  href={item.to}
                  onClick={() => setMobileOpen(false)}
                  className="rounded-lg px-3 py-2.5 text-sm font-medium text-dm-muted hover:bg-dm-secondary hover:text-dm-primary"
                >
                  {item.label}
                </a>
              ) : (
                <NavLink
                  key={item.label}
                  to={item.to}
                  end={item.end}
                  onClick={() => setMobileOpen(false)}
                  className={({ isActive }) =>
                    `rounded-lg px-3 py-2.5 text-sm font-medium ${
                      isActive
                        ? 'bg-dm-accent/15 text-dm-accent'
                        : 'text-dm-muted hover:bg-dm-secondary hover:text-dm-primary'
                    }`
                  }
                >
                  {item.label}
                </NavLink>
              ),
            )}
          </div>
        </nav>
      )}
    </header>
  );
}
