import { useState } from 'react';
import { TOOLS } from '../../data/tools';
import { ToolPageShell } from '../../components/layout/ToolPageShell';
import { UploadZone } from '../../components/upload/UploadZone';
import { LivePreview } from '../../components/preview/LivePreview';
import { useBackendStatus } from '../../hooks/useBackendStatus';
import { deleteDocument, getDocumentFileUrl } from '../../services/api';
import type { DocumentInfo } from '../../types/api';

const TOOL = TOOLS.find((t) => t.id === 'live-preview')!;

export default function LivePreviewPage() {
  const status = useBackendStatus();
  const [doc, setDoc] = useState<DocumentInfo | null>(null);

  const handleRemove = () => {
    if (doc) void deleteDocument(doc.document_id).catch(() => undefined);
    setDoc(null);
  };

  return (
    <ToolPageShell tool={TOOL} maxFileBytes={status.capabilities?.limits.max_file_size_bytes}>
      <UploadZone
        accept=".pdf"
        formatsLabel="PDF"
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

      {doc && !doc.is_encrypted && (
        <LivePreview url={getDocumentFileUrl(doc.document_id)} title={doc.filename} />
      )}
    </ToolPageShell>
  );
}
