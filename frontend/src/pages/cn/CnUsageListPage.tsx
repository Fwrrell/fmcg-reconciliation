import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Eye, FileSpreadsheet, Filter, Plus, Search } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { listCnUsages } from "@/services/cn";
import type { CnStatus, CnSumber, CnUsage } from "@/types/cn";
import { formatRupiah } from "@/lib/promo";
import { can } from "@/lib/permissions";
import { useRole } from "@/app/guards";
import { useAuthStore } from "@/store/useAuthStore";
import { CnUsageCreateModal } from "./CnUsageCreateModal";

function monthBounds(periodeMonth: string): { from?: string; to?: string } {
  if (!periodeMonth) return {};
  const [y, m] = periodeMonth.split("-").map(Number);
  if (!y || !m) return {};
  const lastDay = new Date(y, m, 0).getDate();
  return {
    from: `${periodeMonth}-01`,
    to: `${periodeMonth}-${String(lastDay).padStart(2, "0")}`,
  };
}

export default function CnUsageListPage() {
  const navigate = useNavigate();
  const activeDivisionId = useAuthStore((s) => s.activeDivisionId);
  const role = useRole();
  const canUsage = can(role, "cn.usage");

  const [periodeMonth, setPeriodeMonth] = useState("");
  const [selectedStatus, setSelectedStatus] = useState<CnStatus | "ALL">("ALL");
  const [selectedSumber, setSelectedSumber] = useState<CnSumber | "ALL">("ALL");
  const [search, setSearch] = useState("");
  const [isCreateOpen, setIsCreateOpen] = useState(false);

  const bounds = useMemo(() => monthBounds(periodeMonth), [periodeMonth]);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: [
      "cn-usage-list",
      activeDivisionId,
      periodeMonth,
      selectedStatus,
      selectedSumber,
      search,
    ],
    queryFn: () =>
      listCnUsages({
        division_id: activeDivisionId || undefined,
        periode_from: bounds.from,
        periode_to: bounds.to,
        status: selectedStatus === "ALL" ? undefined : selectedStatus,
        sumber: selectedSumber === "ALL" ? undefined : selectedSumber,
        q: search.trim() || undefined,
        size: 100,
      }),
    enabled: Boolean(activeDivisionId),
  });

  const rows = useMemo(() => data?.data ?? [], [data]);

  const kpi = useMemo(() => {
    const totalCount = rows.length;
    const totalNominal = rows.reduce((sum, r) => sum + r.sum_do, 0);
    const waitingCount = rows.filter((r) => r.status === "SUBMITTED").length;
    const approvedCount = rows.filter((r) => r.status === "APPROVED").length;
    return { totalCount, totalNominal, waitingCount, approvedCount };
  }, [rows]);

  const columns = useMemo<DataTableColumn<CnUsage>[]>(
    () => [
      {
        key: "no_usage",
        header: "No Pemakaian",
        primary: true,
        accessor: (r) => r.no_usage,
        width: "210px",
        cell: (r) => (
          <div className="flex items-center gap-1.5">
            <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {r.no_usage}
            </span>
            {r.koreksi_dari_id && (
              <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">
                Koreksi
              </span>
            )}
          </div>
        ),
      },
      {
        key: "tgl_bayar",
        header: "Tanggal",
        accessor: (r) => r.tgl_bayar || "-",
        width: "120px",
        cell: (r) => (
          <span className="text-xs text-neutral-600 dark:text-neutral-400">
            {r.tgl_bayar || "-"}
          </span>
        ),
      },
      {
        key: "total",
        header: "Total",
        accessor: (r) => r.total,
        align: "right",
        width: "160px",
        cell: (r) => (
          <span
            className={`font-mono text-xs font-bold ${
              r.total < 0
                ? "text-red-600 dark:text-red-400"
                : "text-neutral-900 dark:text-neutral-100"
            }`}
          >
            {formatRupiah(r.total)}
          </span>
        ),
      },
      {
        key: "jumlah_do",
        header: "Jumlah DO",
        accessor: (r) => r.jumlah_do,
        align: "right",
        width: "100px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {r.jumlah_do}
          </span>
        ),
      },
      {
        key: "jumlah_cn",
        header: "Jumlah CN",
        accessor: (r) => r.jumlah_cn,
        align: "right",
        width: "100px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {r.jumlah_cn}
          </span>
        ),
      },
      {
        key: "selisih",
        header: "Selisih",
        accessor: (r) => r.selisih,
        align: "right",
        width: "140px",
        cell: (r) => (
          <span
            className={`font-mono text-xs font-semibold ${
              Math.abs(r.selisih) <= 1
                ? "text-emerald-600 dark:text-emerald-400"
                : "text-amber-600 dark:text-amber-400"
            }`}
          >
            {formatRupiah(r.selisih)}
          </span>
        ),
      },
      {
        key: "status",
        header: "Status",
        accessor: (r) => r.status,
        width: "130px",
        cell: (r) => <StatusBadge status={r.status} />,
      },
      {
        key: "actions",
        header: "Aksi",
        sortable: false,
        align: "center",
        width: "80px",
        cell: (r) => (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={(e) => {
              e.stopPropagation();
              navigate(`/cn-terpakai/${r.id}`);
            }}
            title="Lihat Detail"
          >
            <Eye className="size-4" />
          </Button>
        ),
      },
    ],
    [navigate],
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <PageHeader
          title="CN Terpakai"
          description="Catat pemakaian Credit Note untuk memotong tagihan DO, kwitansi, maupun mutasi BR4."
        />
        {canUsage && (
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => navigate("/import?file_type=CN_BR4")}
              className="flex items-center gap-2"
            >
              <FileSpreadsheet className="size-4" />
              <span>Import BR4</span>
            </Button>
            <Button
              type="button"
              onClick={() => setIsCreateOpen(true)}
              className="flex items-center gap-2 shadow-xs"
            >
              <Plus className="size-4" />
              <span>Input Pemakaian</span>
            </Button>
          </div>
        )}
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Total Dokumen</div>
          <div className="mt-1 font-mono text-2xl font-bold text-neutral-900 dark:text-white">
            {kpi.totalCount}
          </div>
        </div>
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Total Nilai Pemakaian</div>
          <div className="mt-1 font-mono text-2xl font-bold text-neutral-900 dark:text-white">
            {formatRupiah(kpi.totalNominal)}
          </div>
        </div>
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Menunggu Approval</div>
          <div className="mt-1 font-mono text-2xl font-bold text-amber-600 dark:text-amber-400">
            {kpi.waitingCount}
          </div>
        </div>
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Disetujui</div>
          <div className="mt-1 font-mono text-2xl font-bold text-emerald-600 dark:text-emerald-400">
            {kpi.approvedCount}
          </div>
        </div>
      </div>

      {/* Filter bar */}
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-neutral-200/80 bg-white p-3 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="relative min-w-[220px] flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-neutral-400" />
          <Input
            placeholder="Cari no pemakaian, no CN, atau no DO..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9 text-xs"
          />
        </div>

        <div className="flex items-center gap-2">
          <Filter className="size-4 text-neutral-400" />
          <Input
            type="month"
            value={periodeMonth}
            onChange={(e) => setPeriodeMonth(e.target.value)}
            className="w-36 text-xs"
          />
        </div>

        <select
          value={selectedStatus}
          onChange={(e) => setSelectedStatus(e.target.value as CnStatus | "ALL")}
          className="h-9 rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-700 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200"
        >
          <option value="ALL">Status (Semua)</option>
          <option value="DRAFT">Draf</option>
          <option value="SUBMITTED">Menunggu Approval</option>
          <option value="APPROVED">Disetujui</option>
          <option value="REJECTED">Ditolak</option>
        </select>

        <select
          value={selectedSumber}
          onChange={(e) => setSelectedSumber(e.target.value as CnSumber | "ALL")}
          className="h-9 rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-700 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200"
        >
          <option value="ALL">Sumber (Semua)</option>
          <option value="MANUAL">Manual</option>
          <option value="IMPORT">Import</option>
          <option value="LEGACY">Legacy</option>
        </select>
      </div>

      {/* Content */}
      {isLoading ? (
        <div className="flex h-48 items-center justify-center rounded-xl border border-neutral-200 bg-white text-xs text-neutral-500 dark:border-neutral-800 dark:bg-neutral-900">
          Memuat daftar pemakaian CN...
        </div>
      ) : isError ? (
        <ErrorState
          message={
            error instanceof Error
              ? error.message
              : "Gagal memuat daftar pemakaian CN."
          }
          onRetry={() => refetch()}
        />
      ) : rows.length === 0 ? (
        <EmptyState
          title="Belum Ada Dokumen CN Terpakai"
          description="Belum ada catatan pemakaian CN sesuai filter. Klik Input Pemakaian atau Import BR4."
          action={
            canUsage ? (
              <Button
                onClick={() => setIsCreateOpen(true)}
                className="flex items-center gap-2"
              >
                <Plus className="size-4" />
                <span>Input Pemakaian</span>
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-2">
          <div className="rounded-xl border border-neutral-200 bg-white shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
            <DataTable
              rows={rows}
              columns={columns}
              selectable={false}
              searchable={false}
              pageSize={Infinity}
              onRowClick={(r) => navigate(`/cn-terpakai/${r.id}`)}
            />
          </div>
          <div className="px-1 text-xs text-neutral-500">
            Menampilkan{" "}
            <span className="font-semibold text-neutral-800 dark:text-neutral-200">
              {rows.length}
            </span>{" "}
            dokumen
          </div>
        </div>
      )}

      <CnUsageCreateModal
        isOpen={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        onSuccess={(created) => {
          void refetch();
          navigate(`/cn-terpakai/${created.id}`);
        }}
      />
    </div>
  );
}
