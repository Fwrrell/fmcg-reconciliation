import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Check,
  Download,
  Loader2,
  RefreshCw,
  Search,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { formatRupiah } from "@/lib/promo";
import {
  approvePromoEntry,
  downloadPromoExport,
  getApiErrorMessage,
  listPromoEntries,
  rejectPromoEntry,
  type PromoEntryList,
  type PromoEntryRow,
} from "@/services/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { cn } from "@/lib/utils";

const STATUS_FILTERS = [
  { value: "", label: "Semua" },
  { value: "SUBMITTED", label: "Menunggu" },
  { value: "APPROVED", label: "Disetujui" },
  { value: "DRAFT", label: "Draf" },
  { value: "REJECTED", label: "Ditolak" },
];


function formatDate(value: string | null) {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("id-ID", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export default function MonitoringPage() {
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";
  const divisions = useAuthStore((state) => state.divisions);

  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [list, setList] = useState<PromoEntryList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState<PromoEntryRow | null>(null);
  const [rejectReason, setRejectReason] = useState("");

  const activeDivision = divisions.find(
    (division) => division.id === divisionId,
  );
  const canApprove =
    activeDivision?.role === "APPROVER" ||
    activeDivision?.role === "DIVISION_ADMIN";

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setKeyword(search.trim());
      setPage(1);
    }, 350);
    return () => window.clearTimeout(timer);
  }, [search]);

  const load = useCallback(async () => {
    if (!divisionId) return;

    setLoading(true);
    setError(null);

    try {
      const result = await listPromoEntries({
        divisionId,
        status,
        q: keyword,
        page,
        size: 25,
      });
      setList(result);
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal memuat data monitoring."));
    } finally {
      setLoading(false);
    }
  }, [divisionId, status, keyword, page]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleApprove = async (row: PromoEntryRow) => {
    setBusyId(row.id);
    setError(null);
    try {
      await approvePromoEntry(row.id);
      await load();
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal menyetujui entri."));
    } finally {
      setBusyId(null);
    }
  };

  const handleReject = async () => {
    if (!rejecting) return;
    if (rejectReason.trim().length < 10) {
      setError("Alasan penolakan minimal 10 karakter.");
      return;
    }

    setBusyId(rejecting.id);
    setError(null);
    try {
      await rejectPromoEntry(rejecting.id, rejectReason.trim());
      setRejecting(null);
      setRejectReason("");
      await load();
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal menolak entri."));
    } finally {
      setBusyId(null);
    }
  };

  const handleExport = async () => {
    try {
      await downloadPromoExport(divisionId);
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal membuat file export."));
    }
  };

  const rows = list?.data ?? [];
  const meta = list?.meta;
  const totalPages = meta ? Math.max(1, Math.ceil(meta.total / meta.size)) : 1;

  return (
    <div>
      <PageHeader
        title="Monitoring Entri Promo"
        description={`Entri divisi ${activeDivision?.label ?? "aktif"}. Filter, periksa, setujui, dan export.`}
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={handleExport}
            leftIcon={<Download className="h-3.5 w-3.5" />}
          >
            Export
          </Button>
        }
      />

      <div className="pb-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {STATUS_FILTERS.map((filter) => {
              const count = filter.value
                ? meta?.counts?.[filter.value] ?? 0
                : meta?.total;

              return (
                <button
                  key={filter.value || "all"}
                  type="button"
                  onClick={() => {
                    setStatus(filter.value);
                    setPage(1);
                  }}
                  className={cn(
                    "whitespace-nowrap rounded-full px-3 py-1.5 text-xs transition-colors focus-ring",
                    status === filter.value
                      ? "bg-ink-12 text-ink-1"
                      : "bg-panel text-ink-11 shadow-[var(--shadow-button)] hover:text-ink-12",
                  )}
                >
                  {filter.label}
                  {typeof count === "number" && (
                    <span className="ml-1.5 opacity-70">{count}</span>
                  )}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-10" />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Cari kode / nama / outlet"
                aria-label="Cari entri"
                className="h-9 w-56 rounded-lg bg-ink-3 pl-8 pr-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]"
              />
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              aria-label="Muat ulang"
            />
          </div>
        </div>

        {error && (
          <p role="alert" className="mt-4 rounded-lg bg-[var(--status-rejected-tint)] px-3 py-2 text-xs text-[var(--status-rejected-text)]">
            {error}
          </p>
        )}

        <div className="mt-4 overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-ink-2 text-xs text-ink-10">
                <tr>
                  <th className="whitespace-nowrap px-3 py-2.5 font-normal">Tanggal</th>
                  <th className="whitespace-nowrap px-3 py-2.5 font-normal">Kode promo</th>
                  <th className="whitespace-nowrap px-3 py-2.5 font-normal">Nama promo</th>
                  <th className="whitespace-nowrap px-3 py-2.5 font-normal">Jenis</th>
                  <th className="whitespace-nowrap px-3 py-2.5 font-normal">Periode</th>
                  <th className="whitespace-nowrap px-3 py-2.5 font-normal">Outlet</th>
                  <th className="whitespace-nowrap px-3 py-2.5 text-right font-normal">Nominal</th>
                  <th className="whitespace-nowrap px-3 py-2.5 font-normal">Status</th>
                  <th className="whitespace-nowrap px-3 py-2.5 font-normal">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--line)]">
                {loading && (
                  <tr>
                    <td colSpan={9} className="px-3 py-10 text-center text-ink-11">
                      <Loader2 className="mx-auto h-4 w-4 animate-spin" />
                    </td>
                  </tr>
                )}

                {!loading && rows.length === 0 && (
                  <tr>
                    <td colSpan={9} className="px-3 py-10 text-center text-ink-11">
                      Belum ada entri untuk filter ini.
                    </td>
                  </tr>
                )}

                {!loading &&
                  rows.map((row) => (
                    <tr key={row.id} className="h-10 hover:bg-ink-2">
                      <td className="whitespace-nowrap px-3 py-2 text-ink-11">
                        {formatDate(row.created_at)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2">
                        <Link to={`/promo/entri/${row.id}`} state={{ row }} className="text-ink-12 underline-offset-4 hover:underline focus-ring">
                          {row.kode_promo}
                        </Link>
                      </td>
                      <td className="max-w-[200px] px-3 py-2 text-ink-11">
                        <span className="block truncate" title={row.nama_promo}>{row.nama_promo}</span>
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 text-ink-11">
                        {row.jenis_promo.replaceAll("_", " ")}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 text-ink-11">
                        {row.periode ?? "–"}
                      </td>
                      <td className="max-w-[150px] px-3 py-2 text-ink-11">
                        <span className="block truncate" title={row.outlet_name ?? undefined}>{row.outlet_name ?? "–"}</span>
                      </td>
                      <td className="tabular whitespace-nowrap px-3 py-2 text-right text-ink-12">
                        {formatRupiah(row.nominal)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2">
                        <span title={row.reject_reason ?? undefined}>
                          <StatusBadge status={row.status} />
                        </span>
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex items-center justify-end gap-1 whitespace-nowrap">
                          {canApprove && row.status === "SUBMITTED" ? (
                            <>
                              <button
                                type="button"
                                title="Setujui entri"
                                aria-label={`Setujui ${row.kode_promo}`}
                                disabled={busyId === row.id}
                                onClick={() => void handleApprove(row)}
                                className="inline-flex size-8 items-center justify-center rounded-lg text-ink-11 transition-colors hover:bg-ink-3 hover:text-[var(--status-approved-text)] focus-ring disabled:opacity-60"
                              >
                                <Check className="size-4" />
                              </button>
                              <button
                                type="button"
                                title="Tolak entri"
                                aria-label={`Tolak ${row.kode_promo}`}
                                disabled={busyId === row.id}
                                onClick={() => {
                                  setRejecting(row);
                                  setRejectReason("");
                                  setError(null);
                                }}
                                className="inline-flex size-8 items-center justify-center rounded-lg text-ink-11 transition-colors hover:bg-ink-3 hover:text-[var(--status-rejected-text)] focus-ring disabled:opacity-60"
                              >
                                <X className="size-4" />
                              </button>
                            </>
                          ) : (
                            <span className="text-xs text-ink-10">–</span>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between border-t border-line px-3 py-2.5 text-xs text-ink-10">
            <span>
              {meta ? `${meta.total} entri` : "—"}
              {meta && meta.total > 0
                ? ` · halaman ${meta.page} dari ${totalPages}`
                : ""}
            </span>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={page <= 1 || loading}
                onClick={() => setPage((current) => Math.max(1, current - 1))}
              >
                Sebelumnya
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={page >= totalPages || loading}
                onClick={() => setPage((current) => current + 1)}
              >
                Berikutnya
              </Button>
            </div>
          </div>
        </div>
      </div>

      {rejecting && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="absolute inset-0 bg-[var(--backdrop)]" onClick={() => setRejecting(null)} aria-hidden="true" />
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="monitoring-reject-title"
            className="relative w-full max-w-[460px] rounded-xl bg-overlay p-5 shadow-[var(--shadow-modal)]"
          >
            <p id="monitoring-reject-title" className="text-base text-ink-12">
              Tolak entri {rejecting.kode_promo}
            </p>
            <p className="mt-1 text-sm text-ink-11">
              Alasan penolakan akan terlihat oleh pembuat entri.
            </p>

            <label htmlFor="monitoring-reject-reason" className="mt-3 block text-xs text-ink-11">
              Alasan penolakan (minimal 10 karakter)
            </label>
            <textarea
              id="monitoring-reject-reason"
              autoFocus
              value={rejectReason}
              onChange={(event) => setRejectReason(event.target.value)}
              rows={4}
              className="mt-1 w-full rounded-lg bg-ink-3 p-2 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]"
              placeholder="Contoh: nominal tidak sesuai dengan kwitansi"
            />

            <div className="mt-4 flex justify-end gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={() => setRejecting(null)}
                disabled={busyId === rejecting.id}
              >
                Batal
              </Button>
              <Button
                size="sm"
                variant="primary"
                onClick={() => void handleReject()}
                disabled={busyId === rejecting.id}
              >
                {busyId === rejecting.id ? "Menyimpan…" : "Tolak entri"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
