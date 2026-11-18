import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, FileSpreadsheet } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorState } from "@/components/common/ErrorState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { downloadPromoExport, listPromoEntries } from "@/services/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

const STATUS_ORDER = ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED"] as const;
const NOT_AVAILABLE = "Belum tersedia";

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
  const figure = (value: number | undefined) => (query.isLoading ? "…" : value == null ? "–" : value.toLocaleString("id-ID"));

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
        title="Laporan & Export"
        description={`Rekap entri divisi ${activeDivision?.label ?? "-"}. File export mengikuti format 15 kolom standar.`}
        actions={
          <Button
            variant="primary"
            onClick={() => void handleExport()}
            disabled={!activeDivisionId}
            isLoading={exporting}
            loadingText="Menyiapkan…"
            leftIcon={<Download className="size-4" />}
          >
            Export XLSX
          </Button>
        }
      />

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-xl bg-red-50 p-3 text-xs text-red-700 border border-red-200 dark:bg-red-950/30 dark:border-red-900/50 dark:text-red-300"
        >
          {error}
        </div>
      )}

      <section>
        <h2 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">Rekap per status</h2>
        <p className="mt-0.5 text-xs text-neutral-500">Angka dari ringkasan endpoint entri divisi aktif.</p>

        {query.isError ? (
          <div className="mt-3">
            <ErrorState
              message={getApiErrorMessage(query.error, "Gagal memuat rekap.")}
              onRetry={() => void query.refetch()}
            />
          </div>
        ) : (
          <div className="mt-3 overflow-hidden rounded-2xl border border-neutral-200/70 bg-white dark:border-neutral-800/70 dark:bg-neutral-900">
            <table className="w-full text-left text-sm">
              <thead className="bg-neutral-50 text-xs text-neutral-500 dark:bg-neutral-800/50">
                <tr>
                  <th scope="col" className="h-10 px-5 font-medium">Status</th>
                  <th scope="col" className="h-10 px-5 text-right font-medium">Jumlah Entri</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100 dark:divide-neutral-800">
                <tr className="h-11">
                  <td className="px-5 font-semibold text-neutral-900 dark:text-neutral-100">Total entri</td>
                  <td className="tabular px-5 text-right font-semibold text-neutral-900 dark:text-neutral-100">{figure(meta?.total)}</td>
                </tr>
                {STATUS_ORDER.map((status) => (
                  <tr key={status} className="h-11 hover:bg-neutral-50/50 dark:hover:bg-neutral-800/30">
                    <td className="px-5">
                      <StatusBadge status={status} />
                    </td>
                    <td className="tabular px-5 text-right text-neutral-600 dark:text-neutral-300">{figure(meta?.counts?.[status])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-5 dark:border-neutral-800/70 dark:bg-neutral-900">
          <h2 className="flex items-center gap-1.5 text-sm font-semibold text-neutral-900 dark:text-neutral-100">
            <FileSpreadsheet className="size-4 text-neutral-400" />
            Isi File Export
          </h2>
          <p className="mt-2 text-sm text-neutral-600 dark:text-neutral-300 leading-relaxed">
            Berisi data entri divisi aktif dengan format 15 kolom: tanggal, kode promo, nama, jenis promo, periode, outlet, nominal, status, dan data pelengkap lainnya.
          </p>
        </div>

        <div className="rounded-2xl border border-neutral-200/70 bg-white p-5 dark:border-neutral-800/70 dark:bg-neutral-900">
          <h2 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">Rekap lain</h2>
          <ul className="mt-3 flex flex-col text-sm">
            {["Rekap per principal", "Rekap per periode", "Ekspor CSV audit"].map((label) => (
              <li
                key={label}
                className="flex items-center justify-between gap-3 border-b border-neutral-100 dark:border-neutral-800 py-2.5 last:border-b-0"
              >
                <span className="text-neutral-700 dark:text-neutral-300">{label}</span>
                <span className="text-xs text-neutral-400">{NOT_AVAILABLE}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
