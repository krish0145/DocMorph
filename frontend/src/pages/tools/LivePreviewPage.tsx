import { useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { LivePreview } from '../../components/preview/LivePreview';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { deleteDocument, getDocumentPreviewPdfUrl } from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'live-preview')!;

export default function LivePreviewPage() {
  const status = useBackendStatus();
  const [doc, setDoc] = useState<DocumentInfo | null>(null);
  const isWord = doc?.extension === '.docx' || doc?.extension === '.doc';

  const handleRemove = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(null);
  };

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <UploadZone
        accept=".pdf,.docx,.doc"
        formatsLabel="PDF, DOCX, DOC"
        maxSizeBytes={status.capabilities?.limits.max_file_size_bytes}
        uploadedDocs={doc ? [doc] : []}
        onUploaded={(docs) => setDoc(docs[0])}
        onRemove={handleRemove}
        onReplace={handleRemove}
      />

      {doc && doc.is_encrypted && (
        <div className="rounded-xl border border-dm-error/40 bg-dm-error/10 p-4 text-sm text-dm-error">
          This PDF is password-protected and cannot be previewed.
        </div>
      )}

      {doc && isWord && (
        <div className="flex items-start gap-2.5 rounded-xl border border-dm-warning/40 bg-dm-warning/10 p-3.5 text-xs text-dm-warning">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            <strong>Word Preview (via LibreOffice):</strong> Your original{' '}
            {doc.extension.toUpperCase()} file is preserved untouched. Rendering converts to a
            temporary PDF locally and may show minor layout or font differences compared to
            Microsoft Word.
          </span>
        </div>
      )}

      {doc && !doc.is_encrypted && (
        <LivePreview url={getDocumentPreviewPdfUrl(doc.document_id)} title={doc.filename} />
      )}
    </ToolPageShell>
  );
}
