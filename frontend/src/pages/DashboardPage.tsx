import { Link } from "react-router-dom";
import { Download, LayoutList, Plus } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { downloadPromoExport } from "@/services/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";
import { usePromoStore } from "@/store/usePromoStore";
import { can, roleFor } from "@/lib/permissions";
import { useState } from "react";

export default function DashboardPage() {
  const user = useAuthStore((state) => state.user);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const openEntriPromoModal = usePromoStore((state) => state.openEntriPromoModal);

  const activeDivision = divisions.find((division) => division.id === activeDivisionId);
  const role = roleFor(divisions, activeDivisionId);

  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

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
        description={`Divisi aktif: ${activeDivision?.label ?? "-"}${activeDivision ? ` (${activeDivision.code})` : ""}. Semua data dan aksi mengikuti divisi ini.`}
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {can(role, "entri.write") && (
          <button
            type="button"
            onClick={openEntriPromoModal}
            className="flex items-start gap-3 rounded-xl bg-panel p-4 text-left shadow-[var(--shadow-card)] transition-colors hover:bg-ink-2 focus-ring"
          >
            <span className="grid size-9 place-items-center rounded-lg bg-ink-3 text-ink-12">
              <Plus className="size-4" />
            </span>
            <span>
              <span className="block text-sm text-ink-12">Entri Promo</span>
              <span className="mt-0.5 block text-xs text-ink-11">Scan AI, bulk, atau input manual.</span>
            </span>
          </button>
        )}

        <Link
          to="/promo/monitoring"
          className="flex items-start gap-3 rounded-xl bg-panel p-4 text-left shadow-[var(--shadow-card)] transition-colors hover:bg-ink-2 focus-ring"
        >
          <span className="grid size-9 place-items-center rounded-lg bg-ink-3 text-ink-12">
            <LayoutList className="size-4" />
          </span>
          <span>
            <span className="block text-sm text-ink-12">Monitoring Entri</span>
            <span className="mt-0.5 block text-xs text-ink-11">Lihat, filter, setujui, dan export.</span>
          </span>
        </Link>

        <button
          type="button"
          onClick={() => void handleExport()}
          disabled={exporting || !activeDivisionId}
          className="flex items-start gap-3 rounded-xl bg-panel p-4 text-left shadow-[var(--shadow-card)] transition-colors hover:bg-ink-2 focus-ring disabled:opacity-60"
        >
          <span className="grid size-9 place-items-center rounded-lg bg-ink-3 text-ink-12">
            <Download className="size-4" />
          </span>
          <span>
            <span className="block text-sm text-ink-12">Export Master Promo</span>
            <span className="mt-0.5 block text-xs text-ink-11">{exporting ? "Menyiapkan file…" : "Unduh rekap divisi aktif (xlsx)."}</span>
          </span>
        </button>
      </div>

      {exportError && (
        <p role="alert" className="mt-3 rounded-lg bg-[var(--status-rejected-tint)] px-3 py-2 text-xs text-[var(--status-rejected-text)]">
          {exportError}
        </p>
      )}
    </div>
  );
}
