import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  Layers,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Coins,
  Download,
  Plus,
} from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { listRealisasi, downloadRealisasiExport } from "@/services/realisasi";
import type { Realisasi, RealisasiStatus } from "@/types/finance";
import { formatRupiah } from "@/lib/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { RealisasiGenerateModal } from "./RealisasiGenerateModal";
import { RealisasiCreateModal } from "./RealisasiCreateModal";

function formatDateTime(value?: string | null) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("id-ID");
}

export default function RealisasiListPage() {
  const navigate = useNavigate();
  const activeDivisionId = useAuthStore((s) => s.activeDivisionId);
  const [search, setSearch] = useState("");
  const [periodeMonth, setPeriodeMonth] = useState("");
  const [selectedStatus, setSelectedStatus] = useState<RealisasiStatus | "ALL" | "HIDDEN">("ALL");
  const [isGenerateOpen, setIsGenerateOpen] = useState(false);
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [isExporting, setIsExporting] = useState(false);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["realisasi-list", activeDivisionId, periodeMonth, selectedStatus, search],
    queryFn: () =>
      listRealisasi({
        division_id: activeDivisionId || undefined,
        periode_month: periodeMonth || undefined,
        status: selectedStatus === "ALL" ? undefined : selectedStatus,
        q: search.trim() || undefined,
        size: 100,
      }),
  });

  const handleExport = async () => {
    if (!activeDivisionId) return;
    setIsExporting(true);
    try {
      await downloadRealisasiExport(activeDivisionId, {
        periode_month: periodeMonth || undefined,
        status: selectedStatus === "ALL" ? undefined : selectedStatus,
        q: search || undefined,
      });
    } catch (err) {
      console.error("Export failed:", err);
    } finally {
      setIsExporting(false);
    }
  };

  const rows = useMemo(() => {
    let list = data?.data || [];
    if (search.trim()) {
      const q = search.toLowerCase();
      list = list.filter((r) => {
        const matchHeader =
          r.kode_promo?.toLowerCase().includes(q) ||
          r.nama_promo?.toLowerCase().includes(q) ||
          r.no_nd?.toLowerCase().includes(q) ||
          r.periode_month.includes(q);
        if (matchHeader) return true;
        if (r.programs) {
          return r.programs.some(
            (p) =>
              p.kode_promo?.toLowerCase().includes(q) ||
              p.nama_promo?.toLowerCase().includes(q)
          );
        }
        return false;
      });
    }
    return list;
  }, [data?.data, search]);

  const kpis = useMemo(() => {
    const list = data?.data || [];
    const approved = list.filter((r) => r.status === "APPROVED");
    const submitted = list.filter((r) => r.status === "SUBMITTED");
    const draft = list.filter((r) => r.status === "DRAFT");

    const totalApproved = approved.reduce((acc, r) => acc + (r.total_bruto || 0), 0);
    const totalSubmitted = submitted.reduce((acc, r) => acc + (r.total_bruto || 0), 0);
    const totalVariance = list.reduce((acc, r) => acc + Math.abs(r.selisih || 0), 0);

    return {
      totalApproved,
      totalSubmitted,
      totalVariance,
      countApproved: approved.length,
      countSubmitted: submitted.length,
      countDraft: draft.length,
      totalCount: list.length,
    };
  }, [data?.data]);

  const columns = useMemo<DataTableColumn<Realisasi>[]>(
    () => [
      {
        key: "tgl_input",
        header: "Tanggal Input",
        accessor: (r) => r.tgl_input || "-",
        width: "120px",
        cell: (r) => (
          <span className="text-xs text-neutral-600 dark:text-neutral-400">
            {r.tgl_input || "-"}
          </span>
        ),
      },
      {
        key: "created_at",
        header: "Dibuat",
        accessor: (r) => formatDateTime(r.created_at),
        width: "150px",
        cell: (r) => (
          <span className="text-xs text-neutral-600 dark:text-neutral-400">
            {formatDateTime(r.created_at)}
          </span>
        ),
      },
      {
        key: "periode_month",
        header: "Periode",
        accessor: (r) => r.periode_month,
        width: "100px",
        cell: (r) => (
          <span className="font-mono text-xs font-semibold text-neutral-800 dark:text-neutral-200">
            {r.periode_month}
          </span>
        ),
      },
      {
        key: "program",
        header: "Program",
        primary: true,
        accessor: (r) => {
          const primary = r.programs?.find((p) => p.is_primary) || r.programs?.[0];
          return primary?.kode_promo || r.kode_promo || "-";
        },
        width: "220px",
        cell: (r) => {
          const primary = r.programs?.find((p) => p.is_primary) || r.programs?.[0];
          const kode = primary?.kode_promo || r.kode_promo || "Tanpa Kode";
          const nama = primary?.nama_promo || r.nama_promo;
          const extra = (r.programs?.length || 0) > 1 ? r.programs.length - 1 : 0;
          return (
            <div>
              <div className="flex items-center gap-1.5">
                <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
                  {kode}
                </span>
                {extra > 0 && (
                  <span className="rounded-md bg-primary-50 px-1.5 py-0.5 text-[10px] font-medium text-primary-700 dark:bg-primary-950/50 dark:text-primary-300">
                    +{extra} program
                  </span>
                )}
              </div>
              {nama && <div className="line-clamp-1 text-xs text-neutral-500">{nama}</div>}
            </div>
          );
        },
      },
      {
        key: "sumber",
        header: "Sumber",
        accessor: (r) => r.sumber,
        width: "130px",
        cell: (r) => (
          <span className="inline-flex items-center gap-1 rounded-md bg-neutral-100 px-2 py-0.5 text-[11px] font-medium text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
            {r.sumber === "ROLLUP_KWITANSI" || r.sumber === "KWITANSI"
              ? "Kwitansi"
              : r.sumber === "MANUAL"
              ? "Manual"
              : r.sumber === "IMPORT"
              ? "Import"
              : r.sumber === "LEGACY"
              ? "Legacy"
              : r.sumber}
          </span>
        ),
      },
      {
        key: "no_nd",
        header: "No. ND",
        accessor: (r) => r.no_nd || "-",
        width: "140px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {r.no_nd || "-"}
          </span>
        ),
      },
      {
        key: "total_bruto",
        header: "Total Realisasi",
        accessor: (r) => r.total_bruto,
        align: "right",
        multiline: true,
        width: "200px",
        cell: (r) => (
          <div className="text-right font-mono text-xs whitespace-nowrap">
            <div className="font-bold text-neutral-900 dark:text-neutral-100">
              {formatRupiah(r.total_bruto)}
            </div>
            <div className="text-[11px] text-neutral-500">
              Sisa klaim: {formatRupiah(r.claim_remaining ?? r.total_bruto)}
            </div>
          </div>
        ),
      },
      {
        key: "total_claimed",
        header: "Terklaim",
        accessor: (r) => r.total_claimed ?? 0,
        align: "right",
        width: "135px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {formatRupiah(r.total_claimed ?? 0)}
          </span>
        ),
      },
      {
        key: "total_pembanding",
        header: "Pembanding ND",
        accessor: (r) => r.total_pembanding,
        align: "right",
        width: "150px",
        cell: (r) => {
          const hasComp = r.has_pembanding ?? r.total_pembanding > 0;
          return (
            <span className="font-mono text-xs text-neutral-600 dark:text-neutral-400">
              {hasComp ? formatRupiah(r.total_pembanding) : "-"}
            </span>
          );
        },
      },
      {
        key: "selisih",
        header: "Selisih",
        accessor: (r) => r.selisih,
        align: "right",
        width: "130px",
        cell: (r) => {
          const hasComp = r.has_pembanding ?? r.total_pembanding > 0;
          if (!hasComp) return <span className="text-xs text-neutral-400">-</span>;
          const isZero = r.selisih === 0;
          return (
            <span
              className={`font-mono text-xs font-semibold ${
                isZero
                  ? "text-success-600 dark:text-success-400"
                  : "text-amber-600 dark:text-amber-400"
              }`}
            >
              {formatRupiah(r.selisih)}
            </span>
          );
        },
      },
      {
        key: "status",
        header: "Status",
        accessor: (r) => r.visibility_status || r.status,
        width: "130px",
        cell: (r) => <StatusBadge status={r.visibility_status || r.status} />,
      },
    ],
    []
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <PageHeader
          title="Realisasi Promo"
          description="Kelola realisasi promo dari kwitansi yang sudah disetujui dan cocokkan dengan pembanding ND."
        />
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            onClick={handleExport}
            disabled={isExporting || !activeDivisionId}
            className="flex items-center gap-2 shadow-xs"
          >
            <Download className="size-4" />
            <span>Export Excel</span>
          </Button>
          <Button
            variant="outline"
            onClick={() => setIsCreateOpen(true)}
            className="flex items-center gap-2 shadow-xs"
          >
            <Plus className="size-4" />
            <span>Buat Realisasi</span>
          </Button>
          <Button
            onClick={() => setIsGenerateOpen(true)}
            className="flex items-center gap-2 shadow-xs"
          >
            <Layers className="size-4" />
            <span>Generate dari Kwitansi</span>
          </Button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Realisasi Disetujui</span>
            <CheckCircle2 className="size-4 text-success-500" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {formatRupiah(kpis.totalApproved)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {kpis.countApproved} program telah disetujui
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Menunggu Persetujuan</span>
            <Clock className="size-4 text-warning-500" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {formatRupiah(kpis.totalSubmitted)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {kpis.countSubmitted} program menunggu checker
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Draf Realisasi</span>
            <Coins className="size-4 text-primary-500" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {kpis.countDraft}
          </div>
          <div className="mt-1 text-xs text-neutral-500">Program siap diajukan (submit)</div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Total Selisih Pembanding</span>
            <AlertTriangle className="size-4 text-amber-500" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-amber-600 dark:text-amber-400">
            {formatRupiah(kpis.totalVariance)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">Selisih nilai realisasi vs ND</div>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-neutral-200/80 bg-white p-3 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex flex-1 flex-wrap items-center gap-2">
          <div className="relative min-w-[220px] flex-1 max-w-sm">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-neutral-400" />
            <Input
              placeholder="Cari kode promo, nama, atau No. ND..."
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
              placeholder="Semua Periode"
            />
          </div>

          <select
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value as RealisasiStatus | "ALL" | "HIDDEN")}
            className="h-9 rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-700 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200"
          >
            <option value="ALL">Semua Status</option>
            <option value="DRAFT">Draf</option>
            <option value="SUBMITTED">Menunggu Persetujuan</option>
            <option value="APPROVED">Disetujui</option>
            <option value="REJECTED">Ditolak</option>
            <option value="CANCELLED">Dibatalkan</option>
            <option value="HIDDEN">Hidden (Habis)</option>
          </select>
        </div>
      </div>

      {/* Content */}
      {isError ? (
        <ErrorState
          message={error instanceof Error ? error.message : "Terjadi kesalahan sistem."}
          onRetry={() => refetch()}
        />
      ) : rows.length === 0 && !isLoading ? (
        <EmptyState
          title="Belum Ada Realisasi Promo"
          description="Klik 'Generate dari Kwitansi' untuk menggabungkan kwitansi yang sudah disetujui, atau 'Buat Realisasi' untuk input manual."
          action={
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                onClick={() => setIsCreateOpen(true)}
                className="flex items-center gap-2"
              >
                <Plus className="size-4" />
                <span>Buat Realisasi</span>
              </Button>
              <Button onClick={() => setIsGenerateOpen(true)} className="flex items-center gap-2">
                <Layers className="size-4" />
                <span>Generate Realisasi</span>
              </Button>
            </div>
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
              minWidth="1560px"
              onRowClick={(r) => navigate(`/realisasi/${r.id}`)}
            />
          </div>
          <div className="px-1 text-xs text-neutral-500">
            Menampilkan{" "}
            <span className="font-semibold text-neutral-800 dark:text-neutral-200">
              {rows.length}
            </span>{" "}
            data
          </div>
        </div>
      )}

      {/* Manual Create Modal */}
      <RealisasiCreateModal
        isOpen={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        onSuccess={() => refetch()}
      />

      {/* Rollup Generator Modal */}
      <RealisasiGenerateModal
        isOpen={isGenerateOpen}
        onClose={() => setIsGenerateOpen(false)}
        onSuccess={() => refetch()}
        defaultPeriode={periodeMonth}
      />
    </div>
  );
}
