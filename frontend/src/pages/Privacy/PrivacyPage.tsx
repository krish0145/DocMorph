import { AlertTriangle, EyeOff, FolderX, Server, ShieldCheck } from 'lucide-react';
import { useDeploymentInfo } from '../../hooks/useDeploymentInfo';
import { formatBytes } from '../../services/api';

export default function PrivacyPage() {
  const deployment = useDeploymentInfo();
  const ttlMinutes = Math.max(
    1,
    Math.round((deployment.limits?.output_ttl_seconds ?? (deployment.isCloud ? 900 : 1800)) / 60),
  );
  const maxFile = formatBytes(
    deployment.limits?.max_file_size_bytes ?? (deployment.isCloud ? 20 * 1024 * 1024 : 500 * 1024 * 1024),
  );

  return (
    <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8">
      <h1 className="text-3xl font-bold tracking-tight text-dm-primary sm:text-4xl">
        Privacy &amp; Security
      </h1>
      <p className="mt-3 text-base leading-relaxed text-dm-muted">
        DocMorph treats every uploaded document as untrusted input and collects zero personal data,
        analytics, or advertising telemetry.
      </p>

      {deployment.isCloud && (
        <div
          role="note"
          className="mt-6 flex items-start gap-3 rounded-2xl border border-dm-warning/40 bg-dm-warning/10 p-5 text-sm leading-relaxed text-dm-primary"
        >
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-dm-warning" aria-hidden="true" />
          <div className="space-y-1.5">
            <p className="font-semibold">You are viewing a Public Hosted Cloud Deployment</p>
            <p className="text-xs text-dm-muted">
              Uploaded documents are transmitted over HTTPS to a remote hosting server for
              temporary processing and are automatically deleted after approximately {ttlMinutes}{' '}
              minutes (or earlier on service sleep/restart). Standard hosting infrastructure may
              record network access metadata (IP address, request timestamp, HTTP status), and
              standard filesystem deletion does not guarantee cryptographic disk erasure. Do not
              upload highly sensitive personal, legal, medical, or confidential documents. For
              100% offline local privacy, run DocMorph on your own machine from the{' '}
              <a
                href={deployment.sourceUrl}
                target="_blank"
                rel="noreferrer"
                className="font-semibold text-dm-accent underline"
              >
                Corresponding Source Code (AGPL-3.0)
              </a>
              .
            </p>
          </div>
        </div>
      )}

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
            occurs locally on your machine and files do not leave your device. On a hosted cloud
            deployment (active mode: <strong>{deployment.isCloud ? 'Hosted Cloud' : 'Local'}</strong>
            ), uploaded documents are sent to and processed temporarily by the hosting server —
            never assume remote deployments keep files purely in the browser. Current upload cap:{' '}
            <strong>{maxFile}</strong> per file.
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
            expiration ({ttlMinutes} minutes in the current mode), and immediately upon deletion or
            cancellation. In-memory job states reset when the backend restarts.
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
            <li>Extension, magic-byte signature, DOCX ZIP-bomb/macro, size, and page-count validation.</li>
            <li>Sanitized filenames and path-traversal guards on every temp directory operation.</li>
            <li>Unguessable IDs with session-ownership checks to isolate documents and jobs.</li>
            <li>Subprocess calls executed without shell interpolation and bounded by timeouts and POSIX process-group cleanup.</li>
            <li>Pillow decompression-bomb limits and no execution of embedded document scripts.</li>
            <li>
              Open-source under AGPL-3.0-or-later —{' '}
              <a
                href={deployment.sourceUrl}
                target="_blank"
                rel="noreferrer"
                className="font-medium text-dm-accent underline"
              >
                view Corresponding Source
              </a>
              .
            </li>
          </ul>
        </section>
      </div>
    </div>
  );
}
