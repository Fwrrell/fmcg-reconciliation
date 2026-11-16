import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, FileSpreadsheet } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorState } from "@/components/common/ErrorState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { downloadPromoExport, listPromoEntries } from "@/services/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

const STATUS_ORDER = ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED"] as const;

export default function LaporanPage() {
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivision = divisions.find((division) => division.id === activeDivisionId);

  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["laporan-rekap", activeDivisionId],
    enabled: Boolean(activeDivisionId),
    queryFn: () => listPromoEntries({ divisionId: activeDivisionId ?? "", page: 1, size: 1 }),
  });

  const meta = query.data?.meta;

  const handleExport = async () => {
    if (!activeDivisionId) return;
    setExporting(true);
    setError(null);
    try {
      await downloadPromoExport(activeDivisionId);
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal membuat file export."));
    } finally {
      setExporting(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Laporan & export"
        description={`Rekap entri divisi ${activeDivision?.label ?? "-"}. File export mengikuti format 15 kolom yang sudah ada.`}
        actions={
          <button
            type="button"
            onClick={() => void handleExport()}
            disabled={exporting || !activeDivisionId}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] transition-colors hover:bg-[var(--primary-hover)] focus-ring disabled:opacity-60"
          >
            <Download className="size-4" />
            {exporting ? "Menyiapkan…" : "Export xlsx"}
          </button>
        }
      />

      {error && (
        <p role="alert" className="mb-4 rounded-lg bg-[var(--status-rejected-tint)] px-3 py-2 text-xs text-[var(--status-rejected-text)]">
          {error}
        </p>
      )}

      {query.isError ? (
        <ErrorState message={getApiErrorMessage(query.error, "Gagal memuat rekap.")} onRetry={() => void query.refetch()} />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
            <p className="text-xs text-ink-10">Total entri</p>
            <p className="tabular mt-1 text-2xl text-ink-12">{query.isLoading ? "—" : (meta?.total ?? 0)}</p>
          </div>
          {STATUS_ORDER.map((status) => (
            <div key={status} className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
              <StatusBadge status={status} />
              <p className="tabular mt-2 text-2xl text-ink-12">{query.isLoading ? "—" : (meta?.counts?.[status] ?? 0)}</p>
            </div>
          ))}
        </div>
      )}

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="flex items-center gap-1.5 text-sm text-ink-12">
            <FileSpreadsheet className="size-4 text-ink-10" />
            Export master promo (xlsx)
          </h2>
          <p className="mt-1 text-sm text-ink-11">
            Berisi data entri divisi aktif dengan format 15 kolom: tanggal, kode, nama, jenis, periode, outlet, nominal, status, dan kolom pendukung lain.
          </p>
          <p className="mt-2 text-xs text-ink-10">Format 29 kolom dan rekap per principal menunggu keputusan klien (Q15).</p>
        </div>

        <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-sm text-ink-12">Rekap lain</h2>
          <ul className="mt-2 flex flex-col gap-2 text-sm text-ink-11">
            <li className="flex items-center justify-between gap-3 border-b border-line pb-2">
              Rekap per principal
              <button type="button" disabled title="Menunggu API backend" className="h-8 rounded-lg bg-panel px-3 text-xs text-ink-12 shadow-[var(--shadow-button)] disabled:opacity-60">
                Belum tersedia
              </button>
            </li>
            <li className="flex items-center justify-between gap-3 border-b border-line pb-2">
              Rekap per periode
              <button type="button" disabled title="Menunggu API backend" className="h-8 rounded-lg bg-panel px-3 text-xs text-ink-12 shadow-[var(--shadow-button)] disabled:opacity-60">
                Belum tersedia
              </button>
            </li>
            <li className="flex items-center justify-between gap-3">
              Ekspor CSV audit
              <button type="button" disabled title="Menunggu API backend" className="h-8 rounded-lg bg-panel px-3 text-xs text-ink-12 shadow-[var(--shadow-button)] disabled:opacity-60">
                Belum tersedia
              </button>
            </li>
          </ul>
        </div>
      </div>
    </div>
  );
}
