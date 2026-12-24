import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Download,
  Search,
  Filter,
  AlertTriangle,
  Coins,
  FileSpreadsheet,
  Layers,
} from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { getRekapProgram, downloadRekapExcel } from "@/services/rekap";
import type { RekapProgramRow } from "@/types/finance";
import { formatRupiah } from "@/lib/promo";
import { useAuthStore } from "@/store/useAuthStore";

export default function RekapProgramPage() {
  const activeDivisionId = useAuthStore((s) => s.activeDivisionId);
  const [search, setSearch] = useState("");
  const [periodeMonth, setPeriodeMonth] = useState("");
  const [selectedKategori, setSelectedKategori] = useState("");

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["rekap-program", activeDivisionId, periodeMonth, selectedKategori],
    queryFn: () =>
      getRekapProgram({
        division_id: activeDivisionId || undefined,
        periode_month: periodeMonth || undefined,
        kategori: selectedKategori || undefined,
        size: 100,
      }),
  });

  const rows = useMemo(() => {
    let list = data?.data || [];
    if (search.trim()) {
      const q = search.toLowerCase();
      list = list.filter(
        (r) =>
          r.kode_promo.toLowerCase().includes(q) ||
          r.nama_promo.toLowerCase().includes(q)
      );
    }
    return list;
  }, [data?.data, search]);

  const summary = data?.summary || {
    total_anggaran: 0,
    total_realisasi: 0,
    total_claim: 0,
    selisih_total: 0,
    program_count: 0,
  };

  const handleDownloadExcel = async () => {
    try {
      await downloadRekapExcel({
        division_id: activeDivisionId || undefined,
        periode_month: periodeMonth || undefined,
        kategori: selectedKategori || undefined,
      });
    } catch (err) {
      console.error("Gagal mengunduh rekap excel:", err);
    }
  };

  const columns = useMemo<DataTableColumn<RekapProgramRow>[]>(
    () => [
      {
        key: "kode_promo",
        header: "Kode Promo",
        primary: true,
        accessor: (r) => r.kode_promo,
        width: "160px",
        cell: (r) => (
          <div>
            <div className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {r.kode_promo}
            </div>
            <div className="line-clamp-1 text-xs text-neutral-500">{r.nama_promo}</div>
          </div>
        ),
      },
      {
        key: "kategori",
        header: "Kategori",
        accessor: (r) => r.kategori || "-",
        width: "120px",
        cell: (r) => (
          <span className="rounded-md bg-neutral-100 px-2 py-0.5 text-[11px] font-medium text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
            {r.kategori || "UMUM"}
          </span>
        ),
      },
      {
        key: "periode_month",
        header: "Periode",
        accessor: (r) => r.periode_month || "-",
        width: "90px",
        cell: (r) => <span className="font-mono text-xs">{r.periode_month || "-"}</span>,
      },
      {
        key: "anggaran",
        header: "Anggaran (DPP)",
        accessor: (r) => r.anggaran,
        align: "right",
        width: "140px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-600 dark:text-neutral-400">
            {formatRupiah(r.anggaran)}
          </span>
        ),
      },
      {
        key: "total_realisasi",
        header: "Realisasi Kwitansi",
        accessor: (r) => r.total_realisasi,
        align: "right",
        width: "150px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {formatRupiah(r.total_realisasi)}
          </span>
        ),
      },
      {
        key: "total_claim",
        header: "Klaim Diajukan",
        accessor: (r) => r.total_claim,
        align: "right",
        width: "150px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-primary-600 dark:text-primary-400">
            {formatRupiah(r.total_claim)}
          </span>
        ),
      },
      {
        key: "selisih_realisasi_vs_claim",
        header: "Variance (Realisasi - Claim)",
        accessor: (r) => r.selisih_realisasi_vs_claim,
        align: "right",
        width: "180px",
        cell: (r) => {
          const val = r.selisih_realisasi_vs_claim;
          const isZero = val === 0;
          return (
            <span
              className={`font-mono text-xs font-semibold ${
                isZero
                  ? "text-success-600 dark:text-success-400"
                  : "text-amber-600 dark:text-amber-400"
              }`}
            >
              {formatRupiah(val)}
            </span>
          );
        },
      },
      {
        key: "status_reconciled",
        header: "Status Rekonsiliasi",
        accessor: (r) => (r.status_reconciled ? "Seimbang" : "Variance"),
        width: "130px",
        cell: (r) => (
          <span
            className={`inline-block rounded-md px-2 py-0.5 text-[11px] font-semibold ${
              r.status_reconciled
                ? "bg-success-100 text-success-700 dark:bg-success-950/50 dark:text-success-300"
                : "bg-amber-100 text-amber-700 dark:bg-amber-950/50 dark:text-amber-300"
            }`}
          >
            {r.status_reconciled ? "Seimbang" : "Variance"}
          </span>
        ),
      },
      {
        key: "claim_count",
        header: "Jml Klaim",
        accessor: (r) => r.claim_count,
        align: "center",
        width: "90px",
        cell: (r) => <span className="font-mono text-xs font-semibold">{r.claim_count}</span>,
      },
      {
        key: "cn_total",
        header: "CN",
        accessor: (r) => r.cn_total ?? 0,
        align: "right",
        width: "145px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {r.cn_total !== undefined ? formatRupiah(r.cn_total) : "—"}
          </span>
        ),
      },
      {
        key: "cn_terpakai",
        header: "CN Terpakai",
        accessor: (r) => r.cn_terpakai ?? 0,
        align: "right",
        width: "145px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {r.cn_terpakai !== undefined ? formatRupiah(r.cn_terpakai) : "—"}
          </span>
        ),
      },
      {
        key: "status_aging",
        header: "Status Aging",
        accessor: (r) => r.status_aging || "-",
        width: "190px",
        cell: (r) =>
          r.status_aging ? (
            <StatusBadge status={r.status_aging} />
          ) : (
            <span className="text-xs text-neutral-400">—</span>
          ),
      },
    ],
    []
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <PageHeader
          title="Rekap Program"
          description="Pantau perbandingan anggaran, realisasi, claim, dan Credit Note untuk setiap program promo."
        />
        <Button onClick={handleDownloadExcel} className="flex items-center gap-2 shadow-xs">
          <Download className="size-4" />
          <span>Unduh Rekap Excel (.xlsx)</span>
        </Button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Total Anggaran (DPP)</span>
            <Coins className="size-4 text-neutral-400" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {formatRupiah(summary.total_anggaran)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">{summary.program_count} program tercatat</div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Total Realisasi Kwitansi</span>
            <Layers className="size-4 text-primary-500" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-primary-600 dark:text-primary-400">
            {formatRupiah(summary.total_realisasi)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">Pemakaian fisik terverifikasi</div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Total Klaim Diajukan</span>
            <FileSpreadsheet className="size-4 text-neutral-500" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {formatRupiah(summary.total_claim)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">Tagihan distributor ke principal</div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-neutral-500">
            <span className="text-xs font-medium">Total Variance (Realisasi - Claim)</span>
            <AlertTriangle className="size-4 text-amber-500" />
          </div>
          <div className="mt-2 font-mono text-xl font-bold text-amber-600 dark:text-amber-400">
            {formatRupiah(summary.selisih_total)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">Selisih pemakaian vs penagihan</div>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-neutral-200/80 bg-white p-3 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex flex-1 flex-wrap items-center gap-2">
          <div className="relative min-w-[220px] flex-1 max-w-sm">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-neutral-400" />
            <Input
              placeholder="Cari kode promo atau nama..."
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
            value={selectedKategori}
            onChange={(e) => setSelectedKategori(e.target.value)}
            className="h-9 rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-700 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200"
          >
            <option value="">Semua Kategori</option>
            <option value="OFF_INVOICE">Off Invoice</option>
            <option value="ON_INVOICE">On Invoice</option>
            <option value="SEWA_DISPLAY">Sewa Display</option>
            <option value="MAILER">Mailer</option>
            <option value="LISTING_FEE">Listing Fee</option>
          </select>
        </div>

        <div className="text-xs text-neutral-500">
          Menampilkan <span className="font-semibold text-neutral-800 dark:text-neutral-200">{rows.length}</span> program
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
          title="Belum Ada Data Rekonsiliasi"
          description="Data rekonsiliasi program akan muncul setelah master promo terdaftar dan memiliki transaksi realisasi atau klaim."
        />
      ) : (
        <div className="rounded-xl border border-neutral-200 bg-white shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <DataTable
            rows={rows}
            columns={columns}
            selectable={false}
            searchable={false}
            pageSize={Infinity}
            minWidth="1360px"
          />
        </div>
      )}
    </div>
  );
}
