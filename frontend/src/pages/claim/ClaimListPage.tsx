import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  FileText,
  Search,
  Filter,
  Plus,
  CheckCircle2,
  Clock,
  Building,
  Download,
} from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { listClaims, downloadClaimExport } from "@/services/claim";
import type { Claim, ClaimStatus, PrincipalStatus } from "@/types/finance";
import { formatRupiah } from "@/lib/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { ClaimCreateModal } from "./ClaimCreateModal";

function formatDateTime(value?: string | null) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("id-ID");
}

export default function ClaimListPage() {
  const navigate = useNavigate();
  const activeDivisionId = useAuthStore((s) => s.activeDivisionId);
  const [search, setSearch] = useState("");
  const [periodeClaim, setPeriodeClaim] = useState("");
  const [selectedInternalStatus, setSelectedInternalStatus] = useState<ClaimStatus | "ALL" | "HIDDEN">("ALL");
  const [selectedPrincipalStatus, setSelectedPrincipalStatus] = useState<PrincipalStatus | "ALL">("ALL");
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [isExporting, setIsExporting] = useState(false);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: [
      "claim-list",
      activeDivisionId,
      periodeClaim,
      selectedInternalStatus,
      selectedPrincipalStatus,
      search,
    ],
    queryFn: () =>
      listClaims({
        division_id: activeDivisionId || undefined,
        periode_claim: periodeClaim || undefined,
        status: selectedInternalStatus === "ALL" ? undefined : selectedInternalStatus,
        status_principal: selectedPrincipalStatus === "ALL" ? undefined : selectedPrincipalStatus,
        q: search.trim() || undefined,
        size: 100,
      }),
  });

  const rows = useMemo(() => {
    let list = data?.data || [];
    if (search.trim()) {
      const q = search.toLowerCase();
      list = list.filter(
        (r) =>
          r.no_claim.toLowerCase().includes(q) ||
          (r.periode_claim ? r.periode_claim.includes(q) : false) ||
          (r.tgl_claim ? r.tgl_claim.includes(q) : false)
      );
    }
    return list;
  }, [data?.data, search]);

  const handleExport = async () => {
    if (!activeDivisionId) return;
    setIsExporting(true);
    try {
      let pFrom: string | undefined;
      let pTo: string | undefined;
      if (periodeClaim) {
        pFrom = `${periodeClaim}-01`;
        const [y, m] = periodeClaim.split("-").map(Number);
        const lastDay = new Date(y, m, 0).getDate();
        pTo = `${periodeClaim}-${String(lastDay).padStart(2, "0")}`;
      }
      await downloadClaimExport(activeDivisionId, {
        periode_from: pFrom,
        periode_to: pTo,
        status: selectedInternalStatus === "ALL" ? undefined : selectedInternalStatus,
        principal_status:
          selectedPrincipalStatus === "ALL" ? undefined : selectedPrincipalStatus,
        q: search.trim() || undefined,
      });
    } catch (err) {
      console.error("Export klaim failed:", err);
    } finally {
      setIsExporting(false);
    }
  };

  const kpis = useMemo(() => {
    const list = data?.data || [];
    const totalClaimNominal = list.reduce((acc, r) => acc + (r.total_claim || 0), 0);
    const approvedPrincipal = list.reduce(
      (acc, r) => acc + (r.amount_approved_principal || 0),
      0
    );
    const countPrincipalApproved = list.filter(
      (r) => (r.status_principal || (r as any).principal_status) === "DISETUJUI"
    ).length;
    const countPending = list.filter((r) => {
      const s = r.status_principal || (r as any).principal_status;
      return s === "DIAJUKAN" || s === "DIVERIFIKASI";
    }).length;

    return {
      totalClaimNominal,
      approvedPrincipal,
      countPrincipalApproved,
      countPending,
      totalCount: list.length,
    };
  }, [data?.data]);

  const columns = useMemo<DataTableColumn<Claim>[]>(
    () => [
      {
        key: "tgl_claim",
        header: "Tanggal Claim",
        accessor: (r) => r.tgl_claim || "-",
        width: "120px",
        cell: (r) => (
          <span className="text-xs text-neutral-600 dark:text-neutral-400">
            {r.tgl_claim || "-"}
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
        key: "no_claim",
        header: "No Claim",
        primary: true,
        accessor: (r) => r.no_claim,
        width: "160px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {r.no_claim}
          </span>
        ),
      },
      {
        key: "periode_claim",
        header: "Periode",
        accessor: (r) => r.periode_claim,
        width: "100px",
        cell: (r) => (
          <span className="font-mono text-xs font-semibold text-neutral-800 dark:text-neutral-200">
            {r.periode_claim}
          </span>
        ),
      },
      {
        key: "dpp",
        header: "DPP",
        accessor: (r) => r.dpp,
        align: "right",
        width: "130px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-600 dark:text-neutral-400">
            {formatRupiah(r.dpp)}
          </span>
        ),
      },
      {
        key: "ppn",
        header: "PPN",
        accessor: (r) => r.ppn,
        align: "right",
        width: "110px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-500">
            {formatRupiah(r.ppn)}
          </span>
        ),
      },
      {
        key: "pph",
        header: "PPh",
        accessor: (r) => r.pph,
        align: "right",
        width: "110px",
        cell: (r) => (
          <span className="font-mono text-xs text-danger-600 dark:text-danger-400">
            -{formatRupiah(r.pph)}
          </span>
        ),
      },
      {
        key: "total_claim",
        header: "Total Claim (D7)",
        accessor: (r) => r.total_claim,
        align: "right",
        multiline: true,
        width: "190px",
        cell: (r) => (
          <div className="text-right font-mono text-xs whitespace-nowrap">
            <div className="font-bold text-primary-600 dark:text-primary-400">
              {formatRupiah(r.total_claim)}
            </div>
            <div className="text-[11px] text-neutral-500">
              Sisa CN: {formatRupiah(r.cn_remaining ?? r.total_claim)}
            </div>
          </div>
        ),
      },
      {
        key: "cn_allocated",
        header: "Terbayar CN",
        accessor: (r) => r.cn_allocated ?? 0,
        align: "right",
        width: "135px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {formatRupiah(r.cn_allocated ?? 0)}
          </span>
        ),
      },
      {
        key: "status",
        header: "Status Internal",
        accessor: (r) => r.visibility_status || r.status,
        width: "135px",
        cell: (r) => <StatusBadge status={r.visibility_status || r.status} />,
      },
      {
        key: "status_principal",
        header: "Status Principal",
        accessor: (r) => r.status_principal,
        width: "155px",
        cell: (r) => {
          const s = r.status_principal || (r as any).principal_status || "BELUM_DIAJUKAN";
          return <StatusBadge status={s} />;
        },
      },
      {
        key: "amount_approved_principal",
        header: "Disetujui Principal",
        accessor: (r) => r.amount_approved_principal || 0,
        align: "right",
        width: "150px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {r.amount_approved_principal ? formatRupiah(r.amount_approved_principal) : "-"}
          </span>
        ),
      },
    ],
    []
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <PageHeader
          title="Klaim Principal"
          description="Kelola tagihan claim ke principal lengkap dengan perhitungan DPP, PPN, PPh, dan penautan ke realisasi."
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
          <Button onClick={() => setIsCreateOpen(true)} className="flex items-center gap-2 shadow-xs">
            <Plus className="size-4" />
            <span>Buat Claim Baru</span>
          </Button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Total Nilai Klaim</span>
            <FileText className="size-4 text-primary-500" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {formatRupiah(kpis.totalClaimNominal)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {kpis.totalCount} pengajuan klaim tercatat
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Disetujui Principal</span>
            <CheckCircle2 className="size-4 text-success-500" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-success-600 dark:text-success-400">
            {formatRupiah(kpis.approvedPrincipal)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {kpis.countPrincipalApproved} klaim telah disetujui principal
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Sedang Diproses Principal</span>
            <Clock className="size-4 text-warning-500" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {kpis.countPending}
          </div>
          <div className="mt-1 text-xs text-neutral-500">Menunggu keputusan principal</div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Klaim Terbit Periode Ini</span>
            <Building className="size-4 text-neutral-500" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {rows.length}
          </div>
          <div className="mt-1 text-xs text-neutral-500">Sesuai filter aktif</div>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-neutral-200/80 bg-white p-3 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex flex-1 flex-wrap items-center gap-2">
          <div className="relative min-w-[220px] flex-1 max-w-sm">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-neutral-400" />
            <Input
              placeholder="Cari nomor claim atau program..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 text-xs"
            />
          </div>

          <div className="flex items-center gap-2">
            <Filter className="size-4 text-neutral-400" />
            <Input
              type="month"
              value={periodeClaim}
              onChange={(e) => setPeriodeClaim(e.target.value)}
              className="w-36 text-xs"
            />
          </div>

          <select
            value={selectedInternalStatus}
            onChange={(e) => setSelectedInternalStatus(e.target.value as ClaimStatus | "ALL" | "HIDDEN")}
            className="h-9 rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-700 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200"
          >
            <option value="ALL">Status Internal (Semua)</option>
            <option value="DRAFT">Draf</option>
            <option value="SUBMITTED">Menunggu Persetujuan</option>
            <option value="APPROVED">Disetujui Internal</option>
            <option value="REJECTED">Ditolak Internal</option>
            <option value="HIDDEN">Hidden (Lunas CN)</option>
          </select>

          <select
            value={selectedPrincipalStatus}
            onChange={(e) => setSelectedPrincipalStatus(e.target.value as PrincipalStatus | "ALL")}
            className="h-9 rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-700 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200"
          >
            <option value="ALL">Status Principal (Semua)</option>
            <option value="BELUM_DIAJUKAN">Belum Diajukan</option>
            <option value="DIAJUKAN">Diajukan</option>
            <option value="DIVERIFIKASI">Diverifikasi</option>
            <option value="DISETUJUI">Disetujui</option>
            <option value="DITOLAK">Ditolak</option>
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
          title="Belum Ada Pengajuan Klaim"
          description="Buat pengajuan klaim baru untuk menagihkan biaya promo ke principal."
          action={
            <Button onClick={() => setIsCreateOpen(true)} className="flex items-center gap-2">
              <Plus className="size-4" />
              <span>Buat Klaim Baru</span>
            </Button>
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
              minWidth="1380px"
              onRowClick={(r) => navigate(`/claim/${r.id}`)}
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

      {/* Claim Create Modal */}
      <ClaimCreateModal
        isOpen={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        onSuccess={() => refetch()}
      />
    </div>
  );
}
