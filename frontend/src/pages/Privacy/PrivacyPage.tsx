import { EyeOff, FolderX, Server, ShieldCheck } from 'lucide-react';

export default function PrivacyPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8">
      <h1 className="text-3xl font-bold tracking-tight text-dm-primary sm:text-4xl">
        Privacy &amp; Security
      </h1>
      <p className="mt-3 text-base leading-relaxed text-dm-muted">
        DocMorph treats every uploaded document as untrusted input and collects zero personal data,
        analytics, or advertising telemetry.
      </p>

      <div className="mt-8 space-y-5">
        <section className="rounded-2xl border border-dm-border bg-dm-card p-6">
          <div className="flex items-center gap-3">
            <Server className="h-5 w-5 text-dm-accent" aria-hidden="true" />
            <h2 className="text-lg font-semibold text-dm-primary">
              Local Execution vs. Hosted Execution
            </h2>
          </div>
          <p className="mt-3 text-sm leading-relaxed text-dm-muted">
            When you run DocMorph on your own computer (the primary supported mode), all processing
            occurs locally on your machine and files do not leave your device. If someone deploys
            DocMorph on a remote server, uploaded documents are sent to and processed by that
            hosting server — never assume remote deployments keep files purely in the browser.
          </p>
        </section>

        <section className="rounded-2xl border border-dm-border bg-dm-card p-6">
          <div className="flex items-center gap-3">
            <FolderX className="h-5 w-5 text-dm-success" aria-hidden="true" />
            <h2 className="text-lg font-semibold text-dm-primary">No Permanent Storage</h2>
          </div>
          <p className="mt-3 text-sm leading-relaxed text-dm-muted">
            There is no database or permanent file store. Each upload and processing job uses an
            isolated temporary folder cleaned up automatically on startup, periodically after TTL
            expiration (30 minutes default for outputs), and immediately upon deletion or cancellation.
            In-memory job states reset when the backend restarts.
          </p>
        </section>

        <section className="rounded-2xl border border-dm-border bg-dm-card p-6">
          <div className="flex items-center gap-3">
            <EyeOff className="h-5 w-5 text-dm-violet" aria-hidden="true" />
            <h2 className="text-lg font-semibold text-dm-primary">Zero Tracking &amp; No Content Logging</h2>
          </div>
          <p className="mt-3 text-sm leading-relaxed text-dm-muted">
            DocMorph includes no third-party analytics, cookies for advertising, or external CDN
            requests (even fonts are bundled locally). The backend never logs document contents,
            extracted text, names, roll numbers, or document passwords.
          </p>
        </section>

        <section className="rounded-2xl border border-dm-border bg-dm-card p-6">
          <div className="flex items-center gap-3">
            <ShieldCheck className="h-5 w-5 text-dm-accent" aria-hidden="true" />
            <h2 className="text-lg font-semibold text-dm-primary">Input Safety Controls</h2>
          </div>
          <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-dm-muted">
            <li>Extension, magic-byte signature, size, and page-count validation.</li>
            <li>Sanitized filenames and path-traversal guards on every temp directory operation.</li>
            <li>Unguessable IDs with session-ownership checks to isolate documents and jobs.</li>
            <li>Subprocess calls executed without shell interpolation and bounded by timeouts.</li>
            <li>Pillow decompression-bomb limits and no execution of embedded document scripts.</li>
          </ul>
        </section>
      </div>
    </div>
  );
}
