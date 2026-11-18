import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { DivisionForm } from "@/components/divisions/DivisionForm";

export default function PlatformDivisionDetailPage() {
  const { id } = useParams<{ id: string }>();

  return (
    <div>
      <Link
        to="/platform/divisi"
        className="mb-3 inline-flex h-6 items-center gap-1.5 rounded-sm text-xs text-ink-11 transition-colors hover:text-ink-12 focus-ring"
      >
        <ArrowLeft className="size-3.5" aria-hidden="true" />
        Kembali ke daftar divisi
      </Link>

      <PageHeader
        title="Detail & Pengaturan Divisi"
        description={`ID divisi: ${id ?? "—"}. Perbarui label, principal, dan status operasional divisi.`}
      />

      <DivisionForm divisionId={id ?? "—"} />
    </div>
  );
}
