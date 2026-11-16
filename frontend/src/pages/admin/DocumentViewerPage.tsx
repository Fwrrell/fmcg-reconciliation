import { Link, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { DocumentViewer } from "@/components/documents/DocumentViewer";

export default function DocumentViewerPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const [searchParams] = useSearchParams();
  const fileName = searchParams.get("name");

  if (!documentId) {
    return (
      <div>
        <PageHeader title="Penampil dokumen" />
        <EmptyState
          title="Dokumen tidak dipilih"
          description="Buka pratinjau dari halaman kurasi atau detail entri, atau sertakan ID dokumen di URL."
        />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="Penampil dokumen"
        description="Pratinjau halaman pertama dokumen. Zoom dan geser untuk memeriksa detail."
        actions={
          <Link to="/promo/monitoring" className="inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm text-ink-11 focus-ring">
            <ArrowLeft className="size-4" />
            Kembali
          </Link>
        }
      />

      <div className="max-w-[900px]">
        <DocumentViewer documentId={documentId} fileName={fileName} />
      </div>
    </div>
  );
}
