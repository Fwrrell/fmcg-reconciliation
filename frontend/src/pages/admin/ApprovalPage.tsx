import { useCallback, useEffect, useState } from "react";
import { Check, RefreshCw, Search, X } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { approvePromoEntry, getApiErrorMessage, listPromoEntries, rejectPromoEntry, type PromoEntryList, type PromoEntryRow } from "@/services/promo";
import { useAuthStore } from "@/store/useAuthStore";

export default function ApprovalPage() {
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";
  const user = useAuthStore((state) => state.user);

  const [list, setList] = useState<PromoEntryList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [keyword, setKeyword] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState<PromoEntryRow | null>(null);
  const [reason, setReason] = useState("");

  useEffect(() => {
    const timer = window.setTimeout(() => setKeyword(search.trim()), 350);
    return () => window.clearTimeout(timer);
  }, [search]);

  const load = useCallback(async () => {
    if (!divisionId) return;
    setLoading(true);
    setError(null);
    try {
      setList(await listPromoEntries({ divisionId, status: "SUBMITTED", q: keyword, page: 1, size: 50 }));
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal memuat antrian approval."));
    } finally {
      setLoading(false);
    }
  }, [divisionId, keyword]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleApprove = async (row: PromoEntryRow) => {
    setBusyId(row.id);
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
    if (reason.trim().length < 10) {
      setError("Alasan penolakan minimal 10 karakter.");
      return;
    }
    setBusyId(rejecting.id);
    try {
      await rejectPromoEntry(rejecting.id, reason.trim());
      setRejecting(null);
      setReason("");
      await load();
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal menolak entri."));
    } finally {
      setBusyId(null);
    }
  };

  const rows = list?.data ?? [];
  const ownEntry = (row: PromoEntryRow) => row.created_by === user?.username;

  return (
    <div>
      <PageHeader
        title="Antrian approval"
        description="Entri berstatus menunggu dari divisi aktif. Pembuat tidak dapat menyetujui entrinya sendiri."
        actions={
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-ink-10" />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Cari kode / nama"
                aria-label="Cari entri"
                className="h-9 w-56 rounded-lg bg-ink-3 pl-8 pr-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]"
              />
            </div>
            <button
              type="button"
              onClick={() => void load()}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-3 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring"
            >
              <RefreshCw className="size-4" />
              Muat ulang
            </button>
          </div>
        }
      />

      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {loading ? (
        <div className="rounded-xl bg-panel p-6 text-sm text-ink-11 shadow-[var(--shadow-card)]">Memuat antrian…</div>
      ) : rows.length === 0 ? (
        <EmptyState title="Tidak ada entri menunggu" description="Semua entri di divisi ini sudah diputuskan." />
      ) : (
        <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
          <table className="w-full text-left text-sm">
            <thead className="bg-ink-2 text-xs text-ink-10">
              <tr>
                <th className="whitespace-nowrap px-4 py-2.5 font-normal">Kode</th>
                <th className="whitespace-nowrap px-4 py-2.5 font-normal">Nama promo</th>
                <th className="whitespace-nowrap px-4 py-2.5 font-normal">Outlet</th>
                <th className="px-4 py-2.5 text-right font-normal">Nominal</th>
                <th className="whitespace-nowrap px-4 py-2.5 font-normal">Status</th>
                <th className="whitespace-nowrap px-4 py-2.5 font-normal">Aksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--line)]">
              {rows.map((row) => {
                const isOwn = ownEntry(row);
                return (
                  <tr key={row.id} className="h-[44px]">
                    <td className="whitespace-nowrap px-4 py-2 text-ink-12">{row.kode_promo}</td>
                    <td className="max-w-[260px] px-4 py-2 text-ink-11">
                    <span className="block truncate" title={row.nama_promo}>{row.nama_promo}</span>
                  </td>
                    <td className="px-4 py-2 text-ink-11">{row.outlet_name ?? "–"}</td>
                    <td className="tabular whitespace-nowrap px-4 py-2 text-right text-ink-11">Rp {row.nominal.toLocaleString("id-ID")}</td>
                    <td className="px-4 py-2">
                      <StatusBadge status={row.status} />
                    </td>
                    <td className="px-4 py-2">
                      {isOwn ? (
                        <span className="text-xs text-ink-10">Entri sendiri</span>
                      ) : (
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => void handleApprove(row)}
                            disabled={busyId === row.id}
                            className="inline-flex h-8 items-center gap-1 rounded-lg bg-panel px-2.5 text-xs text-ink-12 shadow-[var(--shadow-button)] transition-colors hover:bg-ink-2 focus-ring disabled:opacity-60"
                          >
                            <Check className="size-3.5" />
                            Setujui
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setRejecting(row);
                              setReason("");
                              setError(null);
                            }}
                            disabled={busyId === row.id}
                            className="inline-flex h-8 items-center gap-1 rounded-lg px-2.5 text-xs text-[var(--status-rejected-text)] focus-ring disabled:opacity-60"
                          >
                            <X className="size-3.5" />
                            Tolak
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {rejecting && (
        <div className="mt-4 rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <p className="text-sm text-ink-12">Tolak {rejecting.kode_promo}</p>
          <label htmlFor="approval-reject" className="mt-2 block text-xs text-ink-11">
            Alasan penolakan (minimal 10 karakter)
          </label>
          <textarea
            id="approval-reject"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            rows={3}
            className="mt-1 w-full rounded-lg bg-ink-3 p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
          />
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              onClick={() => void handleReject()}
              disabled={busyId === rejecting.id}
              className="inline-flex h-8 items-center rounded-lg bg-[var(--status-rejected-solid)] px-3 text-xs text-[var(--red-contrast)] focus-ring disabled:opacity-60"
            >
              Kirim penolakan
            </button>
            <button type="button" onClick={() => setRejecting(null)} className="inline-flex h-8 items-center rounded-lg px-3 text-xs text-ink-11 focus-ring">
              Batal
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
