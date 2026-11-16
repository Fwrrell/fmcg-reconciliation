import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Download, LayoutList, Plus, ScanLine } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorState } from "@/components/common/ErrorState";
import { downloadPromoExport, listPromoEntries } from "@/services/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";
import { usePromoStore } from "@/store/usePromoStore";
import { can, roleFor } from "@/lib/permissions";

const TILES = [
  { key: "total", label: "Total entri" },
  { key: "SUBMITTED", label: "Menunggu" },
  { key: "APPROVED", label: "Disetujui" },
  { key: "REJECTED", label: "Ditolak" },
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
          <>
            {can(role, "entri.write") && (
              <button
                type="button"
                onClick={openEntriPromoModal}
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] transition-colors hover:bg-[var(--primary-hover)] focus-ring"
              >
                <Plus className="size-4" />
                Entri Promo
              </button>
            )}
            <button
              type="button"
              onClick={() => void handleExport()}
              disabled={exporting || !activeDivisionId}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] transition-colors hover:bg-ink-2 focus-ring disabled:opacity-60"
            >
              <Download className="size-4" />
              {exporting ? "Menyiapkan…" : "Export"}
            </button>
          </>
        }
      />

      {countsQuery.isError ? (
        <ErrorState message={getApiErrorMessage(countsQuery.error, "Gagal memuat ringkasan.")} onRetry={() => void countsQuery.refetch()} />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {TILES.map((tile) => {
            const value = tile.key === "total" ? counts?.total : counts?.counts?.[tile.key];
            return (
              <div key={tile.key} className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
                <p className="text-xs text-ink-10">{tile.label}</p>
                <p className="tabular mt-1 text-2xl text-ink-12">{countsQuery.isLoading ? "—" : (value ?? 0)}</p>
              </div>
            );
          })}
        </div>
      )}

      <div className="mt-6 grid gap-3 sm:grid-cols-2">
        <Link
          to="/promo/monitoring"
          className="flex items-start gap-3 rounded-xl bg-panel p-4 shadow-[var(--shadow-card)] transition-colors hover:bg-ink-2 focus-ring"
        >
          <span className="grid size-9 place-items-center rounded-lg bg-ink-3 text-ink-12">
            <LayoutList className="size-4" />
          </span>
          <span>
            <span className="block text-sm text-ink-12">Monitoring Entri</span>
            <span className="mt-0.5 block text-xs text-ink-11">Lihat, filter, setujui, dan export.</span>
          </span>
        </Link>

        {can(role, "entri.write") && (
          <button
            type="button"
            onClick={openEntriPromoModal}
            className="flex items-start gap-3 rounded-xl bg-panel p-4 text-left shadow-[var(--shadow-card)] transition-colors hover:bg-ink-2 focus-ring"
          >
            <span className="grid size-9 place-items-center rounded-lg bg-ink-3 text-ink-12">
              <ScanLine className="size-4" />
            </span>
            <span>
              <span className="block text-sm text-ink-12">Scan / input promo</span>
              <span className="mt-0.5 block text-xs text-ink-11">Scan AI, bulk, atau input manual.</span>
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
