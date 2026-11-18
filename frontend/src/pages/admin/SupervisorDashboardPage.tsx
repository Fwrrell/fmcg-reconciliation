import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { ArrowRight, ClipboardCheck, Users } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorState } from "@/components/common/ErrorState";
import { StatCard, StatGrid } from "@/components/easyui/stat-card";
import { Skeleton } from "@/components/easyui/skeleton";
import { Button } from "@/components/ui/button";
import { listPromoEntries } from "@/services/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

const TILES = [
  { key: "SUBMITTED", label: "Menunggu approval", color: "#f59e0b", goodWhen: "up" as const },
  { key: "APPROVED", label: "Disetujui", color: "#10b981", goodWhen: "up" as const },
  { key: "REJECTED", label: "Ditolak", color: "#ef4444", goodWhen: "down" as const },
  { key: "DRAFT", label: "Draf", color: "#6b7280", goodWhen: "up" as const },
] as const;

export default function SupervisorDashboardPage() {
  const navigate = useNavigate();
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivision = divisions.find((division) => division.id === activeDivisionId);

  const query = useQuery({
    queryKey: ["supervisor-dashboard", activeDivisionId],
    enabled: Boolean(activeDivisionId),
    queryFn: () => listPromoEntries({ divisionId: activeDivisionId ?? "", page: 1, size: 1 }),
  });

  const counts = query.data?.meta?.counts;
  const pending = counts?.SUBMITTED;

  return (
    <div>
      <PageHeader
        title="Dasbor Admin Divisi"
        description={`Ringkasan antrean persetujuan dan aktivitas divisi ${activeDivision?.label ?? "-"}.`}
        actions={
          <Button
            variant="primary"
            onClick={() => navigate("/approval")}
            leftIcon={<ClipboardCheck className="size-4" />}
          >
            Buka Antrian
          </Button>
        }
      />

      {query.isError ? (
        <ErrorState message={getApiErrorMessage(query.error, "Gagal memuat ringkasan.")} onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {TILES.map((tile) => (
            <div key={tile.key} className="rounded-2xl border border-neutral-200/70 bg-white p-5 dark:border-neutral-800/70 dark:bg-neutral-900">
              <Skeleton className="h-3 w-24" />
              <Skeleton className="mt-3 h-8 w-16" />
              <Skeleton className="mt-4 h-6 w-full" />
            </div>
          ))}
        </div>
      ) : (
        <StatGrid className="grid-cols-2 md:grid-cols-4">
          {TILES.map((tile) => {
            const rawVal = counts?.[tile.key];
            const val = typeof rawVal === "number" ? rawVal : 0;
            const dummyHistory = [Math.max(0, val - 2), Math.max(0, val - 1), val];

            return (
              <StatCard
                key={tile.key}
                label={tile.label}
                value={val}
                trend={dummyHistory}
                period="Status divisi aktif"
                color={tile.color}
                goodWhen={tile.goodWhen}
                format={(n) => n.toLocaleString("id-ID")}
              />
            );
          })}
        </StatGrid>
      )}

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-5 dark:border-neutral-800/70 dark:bg-neutral-900">
          <h2 className="text-sm font-semibold text-ink-12">Yang perlu ditindak</h2>
          <p className="mt-1 text-sm text-ink-11 leading-relaxed">
            {query.isLoading
              ? "Memuat jumlah entri menunggu…"
              : pending == null
                ? "Jumlah entri menunggu belum dilaporkan endpoint ringkasan."
                : pending === 0
                  ? "Tidak ada entri menunggu approval di divisi ini."
                  : `${pending.toLocaleString("id-ID")} entri menunggu keputusan. Buka antrian untuk menyetujui atau menolak.`}
          </p>
          <div className="mt-4">
            <Button
              variant="outline"
              size="sm"
              onClick={() => navigate("/approval")}
              rightIcon={<ArrowRight className="size-4" />}
            >
              Lihat Antrian
            </Button>
          </div>
        </div>

        <div className="rounded-2xl border border-neutral-200/70 bg-white p-5 dark:border-neutral-800/70 dark:bg-neutral-900">
          <h2 className="flex items-center gap-1.5 text-sm font-semibold text-ink-12">
            <Users className="size-4 text-ink-10" />
            Beban kerja tim
          </h2>
          <p className="mt-1 text-sm text-ink-11 leading-relaxed">
            Kelola akses, peran, dan delegasi persetujuan anggota tim di divisi {activeDivision?.label ?? ""}.
          </p>
          <div className="mt-4">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => navigate("/tim")}
              rightIcon={<ArrowRight className="size-4" />}
            >
              Kelola Tim
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
