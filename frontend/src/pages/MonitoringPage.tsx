import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Check, Download, RefreshCw, Search, X } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Skeleton } from "@/components/easyui/skeleton";
import { Button } from "@/components/ui/button";
import { AnimatedTabs, type TabItem } from "@/components/ui/animated-tabs";
import { FormLabel, Input, Textarea } from "@/components/ui/form";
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
  const isAdmin = useAuthStore((state) => state.isAdmin);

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

  const activeDivision = divisions.find((division) => division.id === divisionId);
  const canApprove =
    activeDivision?.role === "APPROVER" ||
    activeDivision?.role === "DIVISION_ADMIN" ||
    activeDivision?.role === "ADMIN" ||
    activeDivision?.role === "SUPERADMIN" ||
    Boolean(isAdmin);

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

  const tabItems: TabItem[] = useMemo(
    () =>
      STATUS_FILTERS.map((f) => ({
        id: f.value,
        label: f.label,
        badge: f.value === "" ? meta?.total : meta?.counts?.[f.value],
      })),
    [meta]
  );

  const columns = useMemo<DataTableColumn<PromoEntryRow>[]>(
    () => [
      {
        key: "created_at",
        header: "Tanggal",
        accessor: (r) => r.created_at,
        cell: (r) => <span className="text-neutral-500">{formatDate(r.created_at)}</span>,
        width: "115px",
      },
      {
        key: "kode_promo",
        header: "Kode Promo",
        accessor: (r) => r.kode_promo,
        primary: true,
        cell: (r) => {
          const isBucket =
            r.kode_promo?.startsWith("RETUR-") ||
            r.kode_promo?.startsWith("REMOVAL-") ||
            r.jenis_promo === "RETUR" ||
            r.jenis_promo === "REMOVAL";
          return (
            <div className="flex flex-col gap-0.5">
              <Link
                to={`/promo/entri/${r.id}`}
                state={{ row: r }}
                className="font-medium text-neutral-900 underline-offset-4 hover:underline dark:text-neutral-100"
              >
                {r.kode_promo}
              </Link>
              {isBucket && (
                <span className="w-fit rounded bg-purple-500/10 px-1.5 py-0.5 text-[9px] font-semibold text-purple-600 dark:text-purple-400">
                  Bucket Bulanan
                </span>
              )}
            </div>
          );
        },
        width: "140px",
      },
      {
        key: "nama_promo",
        header: "Nama Promo",
        accessor: (r) => r.nama_promo,
        cell: (r) => (
          <span className="block truncate font-medium text-neutral-900 dark:text-neutral-100" title={r.nama_promo}>
            {r.nama_promo}
          </span>
        ),
        width: "minmax(220px, 1.8fr)",
      },
      {
        key: "jenis_promo",
        header: "Jenis",
        accessor: (r) => r.jenis_promo,
        cell: (r) => (
          <span className="capitalize text-neutral-600 dark:text-neutral-400">
            {r.jenis_promo.toLowerCase().replaceAll("_", " ")}
          </span>
        ),
        width: "120px",
      },
      {
        key: "periode",
        header: "Periode",
        accessor: (r) => r.periode ?? "-",
        cell: (r) => (
          <span className="text-neutral-600 dark:text-neutral-400">
            {r.periode ?? "–"}
          </span>
        ),
        width: "110px",
      },
      {
        key: "outlet_name",
        header: "Outlet",
        accessor: (r) => r.outlet_name ?? "-",
        cell: (r) => (
          <span className="block truncate max-w-[140px]" title={r.outlet_name ?? undefined}>
            {r.outlet_name ?? "–"}
          </span>
        ),
        width: "140px",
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
        width: "130px",
      },
      {
        key: "status",
        header: "Status",
        accessor: (r) => r.status,
        cell: (r) => (
          <span title={r.reject_reason ?? undefined}>
            <StatusBadge status={r.status} />
          </span>
        ),
        width: "125px",
      },
      {
        key: "actions",
        header: "Aksi",
        align: "right",
        sortable: false,
        cell: (r) => {
          if (!canApprove || r.status !== "SUBMITTED") {
            return <span className="text-xs text-neutral-400">–</span>;
          }
          return (
            <div className="flex items-center justify-end gap-1">
              <Button
                variant="outline"
                size="icon"
                title="Setujui entri"
                aria-label={`Setujui ${r.kode_promo}`}
                disabled={busyId === r.id}
                onClick={(e) => {
                  e.stopPropagation();
                  void handleApprove(r);
                }}
                className="h-7 w-7 text-emerald-600 hover:bg-emerald-50 hover:text-emerald-700 dark:hover:bg-emerald-950/40"
              >
                <Check className="size-3.5" />
              </Button>
              <Button
                variant="destructive"
                size="icon"
                title="Tolak entri"
                aria-label={`Tolak ${r.kode_promo}`}
                disabled={busyId === r.id}
                onClick={(e) => {
                  e.stopPropagation();
                  setRejecting(r);
                  setRejectReason("");
                  setError(null);
                }}
                className="h-7 w-7"
              >
                <X className="size-3.5" />
              </Button>
            </div>
          );
        },
        width: "90px",
      },
    ],
    [canApprove, busyId, handleApprove]
  );

  return (
    <div>
      <PageHeader
        title="Monitoring Entri Promo"
        description={`Entri divisi ${activeDivision?.label ?? "aktif"}. Filter, periksa, setujui, dan export.`}
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            >
              Muat Ulang
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={handleExport}
              leftIcon={<Download className="h-3.5 w-3.5" />}
            >
              Export
            </Button>
          </div>
        }
      />

      <div className="space-y-4 pb-6">
        {/* Status Tabs and Search */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <AnimatedTabs
            tabs={tabItems}
            activeTab={status}
            onChange={(tabId) => {
              setStatus(tabId);
              setPage(1);
            }}
            variant="pill"
            renderContent={false}
          />

          <div className="w-72">
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Cari kode / nama / outlet…"
              leftIcon={<Search className="h-4 w-4 text-neutral-400" />}
            />
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="flex items-center justify-between rounded-xl bg-red-50 p-3 text-xs text-red-700 border border-red-200 dark:bg-red-950/30 dark:border-red-900/50 dark:text-red-300"
          >
            <span>{error}</span>
            <Button variant="link" size="sm" onClick={() => void load()} className="text-red-700 dark:text-red-300">
              Coba lagi
            </Button>
          </div>
        )}

        {/* Data Table */}
        {loading ? (
          <div className="rounded-2xl border border-neutral-200/70 bg-white p-6 dark:border-neutral-800/70 dark:bg-neutral-900">
            <Skeleton className="h-10 w-full mb-4" />
            <Skeleton className="h-12 w-full mb-2" />
            <Skeleton className="h-12 w-full mb-2" />
            <Skeleton className="h-12 w-full mb-2" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : (
          <div className="rounded-2xl border border-neutral-200/70 bg-white overflow-hidden dark:border-neutral-800/70 dark:bg-neutral-900">
            <DataTable
              rows={rows}
              columns={columns}
              selectable={false}
              searchable={false}
              pageSize={Infinity}
              minWidth="1050px"
              emptyState={
                <div className="py-12 text-center">
                  <p className="text-sm font-medium text-neutral-900 dark:text-neutral-100">
                    Tidak ada entri yang cocok
                  </p>
                  <p className="mt-1 text-xs text-neutral-500">
                    {keyword || status
                      ? "Ubah kata kunci atau pilih tab filter lain."
                      : "Belum ada entri promo yang disubmit."}
                  </p>
                </div>
              }
            />

            {/* Pagination footer */}
            <div className="flex items-center justify-between border-t border-neutral-200/70 px-4 py-3 text-xs text-neutral-500 dark:border-neutral-800/70">
              <span>
                {meta ? `${meta.total} entri total` : "—"}
                {meta && meta.total > 0 ? ` · Halaman ${meta.page} dari ${totalPages}` : ""}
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
        )}
      </div>

      {/* Reject Modal using EasyUI SettleModal */}
      <SettleModal
        open={Boolean(rejecting)}
        onClose={() => !busyId && setRejecting(null)}
        title={rejecting ? `Tolak entri ${rejecting.kode_promo}` : "Tolak entri"}
        description="Alasan penolakan akan dicatat dan dikirimkan ke pembuat entri."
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
              Tolak Entri
            </Button>
          </div>
        }
      >
        <div className="space-y-2">
          <FormLabel required>Alasan penolakan (minimal 10 karakter)</FormLabel>
          <Textarea
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            rows={4}
            placeholder="Contoh: Dokumen kwitansi tidak terbaca atau nominal tidak sesuai promo."
          />
        </div>
      </SettleModal>
    </div>
  );
}
