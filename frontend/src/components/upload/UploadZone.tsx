import { useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import { FileUp, Loader2, RefreshCw, Trash2, UploadCloud, X } from 'lucide-react';
import { formatBytes, uploadFileChunked } from '../../services/api';
import type { DocumentInfo } from '../../types/api';
import { useDeploymentInfo } from '../../hooks/useDeploymentInfo';

interface UploadZoneProps {
  accept: string;
  formatsLabel: string;
  maxSizeBytes?: number;
  multiple?: boolean;
  uploadedDocs?: DocumentInfo[];
  onUploaded: (docs: DocumentInfo[]) => void;
  onRemove?: (docId: string) => void;
  onReplace?: () => void;
  disabled?: boolean;
}

export function UploadZone({
  accept,
  formatsLabel,
  maxSizeBytes = 500 * 1024 * 1024,
  multiple = false,
  uploadedDocs = [],
  onUploaded,
  onRemove,
  onReplace,
  disabled = false,
}: UploadZoneProps) {
  const deployment = useDeploymentInfo();
  const effectiveMaxBytes = deployment.limits?.max_file_size_bytes ?? maxSizeBytes;
  const effectiveChunkSize = deployment.limits?.chunk_size_bytes;
  const inputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [currentName, setCurrentName] = useState('');
  const [error, setError] = useState<string | null>(null);

  const allowedExts = accept
    .split(',')
    .map((s) => s.trim().toLowerCase())
    .filter(Boolean);

  const validateAndUpload = async (fileList: FileList | File[]) => {
    setError(null);
    const files = Array.from(fileList);
    if (!files.length) return;

    const batch = multiple ? files : [files[0]];
    for (const file of batch) {
      const ext = `.${file.name.split('.').pop()?.toLowerCase() ?? ''}`;
      if (allowedExts.length > 0 && !allowedExts.includes(ext)) {
        setError(`Unsupported file '${file.name}'. Allowed formats: ${formatsLabel}.`);
        return;
      }
      if (file.size === 0) {
        setError(`'${file.name}' is empty.`);
        return;
      }
      if (file.size > effectiveMaxBytes) {
        setError(`'${file.name}' exceeds the maximum limit (${formatBytes(effectiveMaxBytes)}).`);
        return;
      }
    }

    const controller = new AbortController();
    abortRef.current = controller;
    setUploading(true);
    setProgress(0);

    try {
      const results: DocumentInfo[] = [];
      for (let i = 0; i < batch.length; i++) {
        const file = batch[i];
        setCurrentName(file.name);
        const doc = await uploadFileChunked(file, {
          chunkSize: effectiveChunkSize,
          signal: controller.signal,
          onProgress: (pct) => {
            const overall = Math.round(((i + pct / 100) / batch.length) * 100);
            setProgress(overall);
          },
        });
        results.push(doc);
      }
      onUploaded(results);
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setError('Upload cancelled.');
      } else {
        setError(err instanceof Error ? err.message : 'Upload failed.');
      }
    } finally {
      setUploading(false);
      setCurrentName('');
      abortRef.current = null;
      if (inputRef.current) inputRef.current.value = '';
    }
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (disabled || uploading) return;
    void validateAndUpload(e.dataTransfer.files);
  };

  const handleSelect = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) void validateAndUpload(e.target.files);
  };

  const handleCancel = () => {
    abortRef.current?.abort();
  };

  return (
    <div className="space-y-3">
      <div
        role="region"
        aria-label="File upload area"
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled && !uploading) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`relative rounded-2xl border-2 border-dashed p-6 text-center transition sm:p-8 ${
          dragging
            ? 'border-dm-accent bg-dm-accent/10'
            : 'border-dm-border bg-dm-card hover:border-dm-accent/50'
        } ${disabled ? 'opacity-60' : ''}`}
      >
        <input
          ref={inputRef}
          type="file"
          accept={accept}
          multiple={multiple}
          disabled={disabled || uploading}
          onChange={handleSelect}
          className="sr-only"
          aria-label={`Upload ${formatsLabel} file`}
        />

        {uploading ? (
          <div className="mx-auto max-w-md space-y-3">
            <Loader2 className="mx-auto h-8 w-8 animate-spin text-dm-accent" />
            <p className="truncate text-sm font-semibold text-dm-primary">
              Uploading {currentName}… {progress}%
            </p>
            <div className="h-2 w-full overflow-hidden rounded-full bg-dm-secondary">
              <div
                className="h-full bg-gradient-to-r from-dm-accent to-dm-violet transition-all duration-150"
                style={{ width: `${progress}%` }}
              />
            </div>
            <button
              type="button"
              onClick={handleCancel}
              className="inline-flex items-center gap-1.5 rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary hover:border-dm-error/50 hover:text-dm-error"
            >
              <X className="h-3.5 w-3.5" />
              Cancel upload
            </button>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-dm-accent/15 text-dm-accent">
              <UploadCloud className="h-6 w-6" aria-hidden="true" />
            </div>
            <div>
              <p className="text-sm font-semibold text-dm-primary">
                Drag and drop {multiple ? 'files' : 'a file'} here, or browse from your device
              </p>
              <p className="mt-1 text-xs text-dm-muted">
                Supported: {formatsLabel} · Max {formatBytes(effectiveMaxBytes)} per file ·{' '}
                {deployment.isCloud
                  ? 'Chunked upload to temporary hosted server'
                  : 'Chunked local upload'}
              </p>
            </div>
            <button
              type="button"
              disabled={disabled}
              onClick={() => inputRef.current?.click()}
              className="inline-flex items-center gap-2 rounded-xl bg-dm-accent px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-dm-accent/90 disabled:opacity-60"
            >
              <FileUp className="h-4 w-4" aria-hidden="true" />
              {multiple && uploadedDocs.length > 0 ? 'Add More Files' : 'Browse Files'}
            </button>
          </div>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-dm-error/40 bg-dm-error/10 px-4 py-2.5 text-sm text-dm-error"
        >
          {error}
        </div>
      )}

      {!multiple && uploadedDocs.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-dm-border bg-dm-card px-4 py-3 text-sm">
          <div className="min-w-0">
            <p className="truncate font-semibold text-dm-primary">{uploadedDocs[0].filename}</p>
            <p className="text-xs text-dm-muted">
              {formatBytes(uploadedDocs[0].size_bytes)}
              {uploadedDocs[0].page_count > 0
                ? ` · ${uploadedDocs[0].page_count} page${uploadedDocs[0].page_count === 1 ? '' : 's'}`
                : ''}
              {uploadedDocs[0].scanned_page_count > 0
                ? ` · ${uploadedDocs[0].scanned_page_count} scanned page(s) detected`
                : ''}
            </p>
          </div>
          <div className="flex items-center gap-2">
            {onReplace && (
              <button
                type="button"
                onClick={() => {
                  onReplace();
                  inputRef.current?.click();
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-primary hover:border-dm-accent/50"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Replace
              </button>
            )}
            {onRemove && (
              <button
                type="button"
                onClick={() => onRemove(uploadedDocs[0].document_id)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-dm-border bg-dm-secondary px-3 py-1.5 text-xs font-medium text-dm-muted hover:border-dm-error/50 hover:text-dm-error"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Remove
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
