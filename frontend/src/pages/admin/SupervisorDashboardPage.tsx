import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowRight, ClipboardCheck, Users } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorState } from "@/components/common/ErrorState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { listPromoEntries } from "@/services/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

const TILES = [
  { key: "SUBMITTED", label: "Menunggu approval" },
  { key: "APPROVED", label: "Disetujui" },
  { key: "REJECTED", label: "Ditolak" },
  { key: "DRAFT", label: "Draf" },
] as const;

export default function SupervisorDashboardPage() {
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivision = divisions.find((division) => division.id === activeDivisionId);

  const query = useQuery({
    queryKey: ["supervisor-dashboard", activeDivisionId],
    enabled: Boolean(activeDivisionId),
    queryFn: () => listPromoEntries({ divisionId: activeDivisionId ?? "", page: 1, size: 1 }),
  });

  const meta = query.data?.meta;
  const pending = meta?.counts?.SUBMITTED ?? 0;

  return (
    <div>
      <PageHeader
        title="Dasbor supervisor"
        description={`Ringkasan antrian dan beban kerja divisi ${activeDivision?.label ?? "-"}.`}
        actions={
          <Link
            to="/approval"
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] transition-colors hover:bg-[var(--primary-hover)] focus-ring"
          >
            <ClipboardCheck className="size-4" />
            Buka antrian
          </Link>
        }
      />

      {query.isError ? (
        <ErrorState message={getApiErrorMessage(query.error, "Gagal memuat ringkasan.")} onRetry={() => void query.refetch()} />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {TILES.map((tile) => (
            <div key={tile.key} className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs text-ink-10">{tile.label}</p>
                <StatusBadge status={tile.key} />
              </div>
              <p className="tabular mt-2 text-2xl text-ink-12">{query.isLoading ? "—" : (meta?.counts?.[tile.key] ?? 0)}</p>
            </div>
          ))}
        </div>
      )}

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-sm text-ink-12">Yang perlu ditindak</h2>
          <p className="mt-1 text-sm text-ink-11">
            {pending === 0
              ? "Tidak ada entri menunggu approval di divisi ini."
              : `${pending} entri menunggu keputusan. Buka antrian untuk menyetujui atau menolak.`}
          </p>
          <Link
            to="/approval"
            className="mt-3 inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] transition-colors hover:bg-ink-2 focus-ring"
          >
            Lihat antrian
            <ArrowRight className="size-4" />
          </Link>
        </div>

        <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="flex items-center gap-1.5 text-sm text-ink-12">
            <Users className="size-4 text-ink-10" />
            Beban kerja tim
          </h2>
          <p className="mt-1 text-sm text-ink-11">
            Rekap jumlah entri per anggota belum tersedia: endpoint ringkasan per pembuat belum ada.
          </p>
          <Link
            to="/tim"
            className="mt-3 inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] transition-colors hover:bg-ink-2 focus-ring"
          >
            Lihat tim
            <ArrowRight className="size-4" />
          </Link>
        </div>
      </div>
    </div>
  );
}
