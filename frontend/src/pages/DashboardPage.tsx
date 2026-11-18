import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Download, LayoutList, Plus, ScanLine, UploadCloud } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorState } from "@/components/common/ErrorState";
import { StatCard, StatGrid } from "@/components/easyui/stat-card";
import { Skeleton } from "@/components/easyui/skeleton";
import { Button } from "@/components/ui/button";
import { downloadPromoExport, listPromoEntries } from "@/services/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";
import { usePromoStore } from "@/store/usePromoStore";
import { can, roleFor } from "@/lib/permissions";

const TILES = [
  { key: "total", label: "Total entri", color: "#3b82f6", goodWhen: "up" as const },
  { key: "SUBMITTED", label: "Menunggu", color: "#f59e0b", goodWhen: "up" as const },
  { key: "APPROVED", label: "Disetujui", color: "#10b981", goodWhen: "up" as const },
  { key: "REJECTED", label: "Ditolak", color: "#ef4444", goodWhen: "down" as const },
] as const;

export default function DashboardPage() {
  const user = useAuthStore((state) => state.user);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const openEntriPromoModal = usePromoStore((state) => state.openEntriPromoModal);

  const activeDivision = divisions.find((division) => division.id === activeDivisionId);
  const role = roleFor(divisions, activeDivisionId);

  const countsQuery = useQuery({
    queryKey: ["dashboard-counts", activeDivisionId],
    enabled: Boolean(activeDivisionId),
    queryFn: () => listPromoEntries({ divisionId: activeDivisionId ?? "", page: 1, size: 1 }),
  });

  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const counts = useMemo(() => countsQuery.data?.meta, [countsQuery.data]);
  const canWrite = can(role, "entri.write");

  const handleExport = async () => {
    if (!activeDivisionId) return;
    setExporting(true);
    setExportError(null);
    try {
      await downloadPromoExport(activeDivisionId);
    } catch (error) {
      setExportError(getApiErrorMessage(error, "Gagal membuat file export."));
    } finally {
      setExporting(false);
    }
  };

  return (
    <div>
      <PageHeader
        title={`Selamat datang, ${user?.full_name || user?.username || "Pengguna"}`}
        description={`Divisi aktif: ${activeDivision?.label ?? "-"}${activeDivision ? ` (${activeDivision.code})` : ""}.`}
        actions={
          <div className="flex items-center gap-2">
            {canWrite && (
              <Button
                variant="primary"
                onClick={openEntriPromoModal}
                leftIcon={<Plus className="size-4" />}
              >
                Entri Promo
              </Button>
            )}
            <Button
              variant="outline"
              onClick={() => void handleExport()}
              disabled={!activeDivisionId}
              isLoading={exporting}
              loadingText="Menyiapkan…"
              leftIcon={<Download className="size-4" />}
            >
              Export
            </Button>
          </div>
        }
      />

      {countsQuery.isError ? (
        <ErrorState
          message={getApiErrorMessage(countsQuery.error, "Gagal memuat ringkasan.")}
          onRetry={() => void countsQuery.refetch()}
        />
      ) : countsQuery.isLoading ? (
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
            const rawVal = tile.key === "total" ? counts?.total : counts?.counts?.[tile.key];
            const val = typeof rawVal === "number" ? rawVal : 0;
            const dummyHistory = [Math.max(0, val - 3), Math.max(0, val - 1), val];

            return (
              <StatCard
                key={tile.key}
                label={tile.label}
                value={val}
                trend={dummyHistory}
                period="Data divisi aktif"
                color={tile.color}
                goodWhen={tile.goodWhen}
                format={(n) => n.toLocaleString("id-ID")}
              />
            );
          })}
        </StatGrid>
      )}

      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        <Link
          to="/promo/monitoring"
          className="flex items-start gap-3 rounded-2xl border border-neutral-200/70 bg-white p-5 transition-colors duration-150 ease-out hover:border-neutral-300 hover:bg-neutral-50/60 dark:border-neutral-800/70 dark:bg-neutral-900 dark:hover:border-neutral-700 focus-ring"
        >
          <span className="grid size-10 place-items-center rounded-xl bg-neutral-100 text-neutral-800 dark:bg-neutral-800 dark:text-neutral-200">
            <LayoutList className="size-5" />
          </span>
          <span>
            <span className="block text-sm font-medium text-ink-12">Monitoring Entri</span>
            <span className="mt-0.5 block text-xs text-ink-11">Lihat, filter, setujui, dan export entri klaim promo.</span>
          </span>
        </Link>

        {canWrite && (
          <Link
            to="/import"
            className="flex items-start gap-3 rounded-2xl border border-neutral-200/70 bg-white p-5 transition-colors duration-150 ease-out hover:border-neutral-300 hover:bg-neutral-50/60 dark:border-neutral-800/70 dark:bg-neutral-900 dark:hover:border-neutral-700 focus-ring"
          >
            <span className="grid size-10 place-items-center rounded-xl bg-neutral-100 text-neutral-800 dark:bg-neutral-800 dark:text-neutral-200">
              <UploadCloud className="size-5" />
            </span>
            <span>
              <span className="block text-sm font-medium text-ink-12">Impor Dokumen</span>
              <span className="mt-0.5 block text-xs text-ink-11">Staging Vermis ZIP, FCID XLSX, atau Nota Retur PDF.</span>
            </span>
          </Link>
        )}

        {canWrite && (
          <button
            type="button"
            onClick={openEntriPromoModal}
            className="flex items-start gap-3 rounded-2xl border border-neutral-200/70 bg-white p-5 text-left transition-colors duration-150 ease-out hover:border-neutral-300 hover:bg-neutral-50/60 dark:border-neutral-800/70 dark:bg-neutral-900 dark:hover:border-neutral-700 focus-ring cursor-pointer"
          >
            <span className="grid size-10 place-items-center rounded-xl bg-neutral-100 text-neutral-800 dark:bg-neutral-800 dark:text-neutral-200">
              <ScanLine className="size-5" />
            </span>
            <span>
              <span className="block text-sm font-medium text-ink-12">Scan / Input Promo</span>
              <span className="mt-0.5 block text-xs text-ink-11">Ekstraksi berkas via AI, entri bulk CSV, atau input manual.</span>
            </span>
          </button>
        )}
      </div>

      {exportError && (
        <p role="alert" className="mt-3 rounded-lg bg-[var(--status-rejected-tint)] px-3 py-2 text-xs text-[var(--status-rejected-text)]">
          {exportError}
        </p>
      )}
    </div>
  );
}
