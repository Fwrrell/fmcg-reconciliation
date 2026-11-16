import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { DivisionForm } from "@/components/divisions/DivisionForm";

/** E6 division detail/edit. Form is complete; persistence waits for `GET/PATCH /divisions/{id}`. */
export default function PlatformDivisionDetailPage() {
  const { id } = useParams<{ id: string }>();

  return (
    <div>
      <Link
        to="/platform/divisi"
        className="mb-3 inline-flex items-center gap-1.5 text-xs text-ink-11 transition-colors hover:text-ink-12 focus-ring"
      >
        <ArrowLeft className="size-3.5" aria-hidden="true" />
        Kembali ke daftar divisi
      </Link>

      <PageHeader
        title="Detail divisi"
        description={`ID divisi: ${id ?? "-"}. Ubah label, principal, dan status aktif divisi.`}
      />

      <DivisionForm divisionId={id ?? "-"} />
    </div>
  );
}
