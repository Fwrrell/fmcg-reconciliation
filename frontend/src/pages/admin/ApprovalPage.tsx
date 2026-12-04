import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Check, RefreshCw, Search, X } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Skeleton } from "@/components/easyui/skeleton";
import { Button } from "@/components/ui/button";
import { FormLabel, Input, Textarea } from "@/components/ui/form";
import { formatRupiah } from "@/lib/promo";
import {
  approvePromoEntry,
  getApiErrorMessage,
  listPromoEntries,
  rejectPromoEntry,
  type PromoEntryList,
  type PromoEntryRow,
} from "@/services/promo";
import { useAuthStore } from "@/store/useAuthStore";

export default function ApprovalPage() {
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";
  const user = useAuthStore((state) => state.user);

  const [list, setList] = useState<PromoEntryList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [reasonError, setReasonError] = useState<string | null>(null);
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
    setActionError(null);
    try {
      await approvePromoEntry(row.id);
      await load();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menyetujui entri."));
    } finally {
      setBusyId(null);
    }
  };

  const handleReject = async () => {
    if (!rejecting) return;
    if (reason.trim().length < 10) {
      setReasonError("Alasan penolakan minimal 10 karakter.");
      return;
    }
    setBusyId(rejecting.id);
    setActionError(null);
    try {
      await rejectPromoEntry(rejecting.id, reason.trim());
      setRejecting(null);
      setReason("");
      await load();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menolak entri."));
    } finally {
      setBusyId(null);
    }
  };

  const rows = list?.data ?? [];
  const ownEntry = (row: PromoEntryRow) =>
    Boolean(row.created_by) &&
    (row.created_by === user?.username || row.created_by === user?.full_name);

  const columns = useMemo<DataTableColumn<PromoEntryRow>[]>(
    () => [
      {
        key: "kode_promo",
        header: "Kode Promo",
        accessor: (r) => r.kode_promo,
        primary: true,
        cell: (r) => (
          <Link
            to={`/promo/entri/${r.id}`}
            state={{ row: r }}
            className="font-medium text-neutral-900 underline-offset-4 hover:underline dark:text-neutral-100"
          >
            {r.kode_promo}
          </Link>
        ),
        width: "150px",
      },
      {
        key: "nama_promo",
        header: "Nama Promo",
        accessor: (r) => r.nama_promo,
        cell: (r) => (
          <span className="block truncate max-w-[240px]" title={r.nama_promo}>
            {r.nama_promo}
          </span>
        ),
        width: "2fr",
      },
      {
        key: "outlet_name",
        header: "Outlet",
        accessor: (r) => r.outlet_name ?? "-",
        cell: (r) => (
          <span className="block truncate max-w-[150px]" title={r.outlet_name ?? undefined}>
            {r.outlet_name ?? "–"}
          </span>
        ),
        width: "150px",
      },
      {
        key: "nominal",
        header: "Nominal",
        align: "right",
        accessor: (r) => r.nominal,
        cell: (r) => (
          <span className="tabular font-medium text-neutral-900 dark:text-neutral-100">
            {formatRupiah(r.nominal)}
          </span>
        ),
        width: "140px",
      },
      {
        key: "status",
        header: "Status",
        accessor: (r) => r.status,
        cell: (r) => <StatusBadge status={r.status} />,
        width: "120px",
      },
      {
        key: "actions",
        header: "Aksi",
        align: "right",
        sortable: false,
        cell: (r) => {
          const isOwn = ownEntry(r);
          if (isOwn) {
            return <span className="text-xs text-neutral-400">Entri sendiri</span>;
          }
          return (
            <div className="flex items-center justify-end gap-1.5">
              <Button
                variant="outline"
                size="sm"
                disabled={busyId === r.id}
                onClick={(e) => {
                  e.stopPropagation();
                  void handleApprove(r);
                }}
                leftIcon={<Check className="size-3.5 text-emerald-600" />}
              >
                Setujui
              </Button>
              <Button
                variant="destructive"
                size="sm"
                disabled={busyId === r.id}
                onClick={(e) => {
                  e.stopPropagation();
                  setRejecting(r);
                  setReason("");
                  setReasonError(null);
                  setActionError(null);
                }}
                leftIcon={<X className="size-3.5" />}
              >
                Tolak
              </Button>
            </div>
          );
        },
        width: "180px",
      },
    ],
    [busyId, user?.username, user?.full_name, handleApprove]
  );

  return (
    <div>
      <PageHeader
        title="Antrean Approval"
        description="Daftar entri promo yang menunggu approval di divisi ini. Pembuat entri tidak dapat approve miliknya sendiri."
        actions={
          <div className="flex items-center gap-2">
            <div className="w-64">
              <Input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Cari kode / nama…"
                leftIcon={<Search className="size-4 text-neutral-400" />}
              />
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              leftIcon={<RefreshCw className="size-4" />}
            >
              Muat Ulang
            </Button>
          </div>
        }
      />

      {actionError && (
        <div
          role="alert"
          className="mb-4 rounded-xl bg-red-50 p-3 text-xs text-red-700 border border-red-200 dark:bg-red-950/30 dark:border-red-900/50 dark:text-red-300"
        >
          {actionError}
        </div>
      )}

      {error ? (
        <ErrorState message={error} onRetry={() => void load()} />
      ) : loading ? (
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-6 dark:border-neutral-800/70 dark:bg-neutral-900">
          <Skeleton className="h-10 w-full mb-4" />
          <Skeleton className="h-12 w-full mb-2" />
          <Skeleton className="h-12 w-full mb-2" />
          <Skeleton className="h-12 w-full" />
        </div>
      ) : rows.length === 0 ? (
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-12 text-center dark:border-neutral-800/70 dark:bg-neutral-900">
          <EmptyState
            title="Tidak ada entri menunggu"
            description={
              keyword
                ? `Tidak ada entri menunggu yang cocok dengan "${keyword}". Hapus kata kunci untuk melihat seluruh antrean.`
                : "Semua pengajuan entri promo di divisi ini sudah ditindaklanjuti."
            }
          />
        </div>
      ) : (
        <div className="rounded-2xl border border-neutral-200/70 bg-white overflow-hidden dark:border-neutral-800/70 dark:bg-neutral-900">
          <DataTable
            rows={rows}
            columns={columns}
            selectable={false}
            searchable={false}
            pageSize={Infinity}
          />
        </div>
      )}

      {/* SettleModal for Rejecting */}
      <SettleModal
        open={Boolean(rejecting)}
        onClose={() => !busyId && setRejecting(null)}
        title={rejecting ? `Tolak entri ${rejecting.kode_promo}` : "Tolak entri"}
        description="Alasan penolakan minimal 10 karakter dan akan tersimpan di riwayat entri."
        footer={
          <div className="flex justify-end gap-2 w-full">
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setRejecting(null)}
              disabled={busyId === rejecting?.id}
            >
              Batal
            </Button>
            <Button
              size="sm"
              variant="destructive"
              isLoading={busyId === rejecting?.id}
              loadingText="Menyimpan…"
              onClick={() => void handleReject()}
            >
              Kirim Penolakan
            </Button>
          </div>
        }
      >
        <div className="space-y-2">
          <FormLabel required>Alasan Penolakan</FormLabel>
          <Textarea
            value={reason}
            onChange={(e) => {
              setReason(e.target.value);
              if (reasonError) setReasonError(null);
            }}
            rows={4}
            placeholder="Contoh: Dokumen kwitansi atau potongan harga tidak sesuai ketentuan."
            error={Boolean(reasonError)}
          />
          {reasonError && (
            <p className="text-xs text-rose-600 font-medium">{reasonError}</p>
          )}
        </div>
      </SettleModal>
    </div>
  );
}
