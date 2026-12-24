import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { AlertCircle, Download, Eye, FileSpreadsheet, Filter, Plus, Search } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { downloadCnExport, listCreditNotes } from "@/services/cn";
import type { CnJenis, CnListItem, CnStatus, CnSumber } from "@/types/cn";
import { formatRupiah } from "@/lib/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { can } from "@/lib/permissions";
import { useRole } from "@/app/guards";
import { useAuthStore } from "@/store/useAuthStore";
import { CnCreateModal } from "./CnCreateModal";

interface CnListPageProps {
  jenis?: CnJenis;
}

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

export default function CnListPage({ jenis }: CnListPageProps) {
  const navigate = useNavigate();
  const activeDivisionId = useAuthStore((s) => s.activeDivisionId);
  const role = useRole();
  const canWrite = can(role, "cn.write");
  const canExport = can(role, "cn.export");
  const activeJenis: CnJenis = jenis ?? "CN";
  const isTf = activeJenis === "TF";

  const [periodeMonth, setPeriodeMonth] = useState("");
  const [selectedStatus, setSelectedStatus] = useState<CnStatus | "ALL" | "HIDDEN">("ALL");
  const [selectedSumber, setSelectedSumber] = useState<CnSumber | "ALL">("ALL");
  const [search, setSearch] = useState("");
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const bounds = useMemo(() => monthBounds(periodeMonth), [periodeMonth]);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: [
      "cn-list",
      activeDivisionId,
      activeJenis,
      periodeMonth,
      selectedStatus,
      selectedSumber,
      search,
    ],
    queryFn: () =>
      listCreditNotes({
        division_id: activeDivisionId || undefined,
        periode_from: bounds.from,
        periode_to: bounds.to,
        status: selectedStatus === "ALL" ? undefined : selectedStatus,
        sumber: selectedSumber === "ALL" ? undefined : selectedSumber,
        jenis: activeJenis,
        q: search.trim() || undefined,
        size: 100,
      }),
    enabled: Boolean(activeDivisionId),
  });

  const rows = data?.data ?? [];

  const handleExport = async () => {
    if (!activeDivisionId) return;
    setIsExporting(true);
    setExportError(null);
    try {
      await downloadCnExport({
        division_id: activeDivisionId,
        periode_from: bounds.from,
        periode_to: bounds.to,
        status: selectedStatus === "ALL" ? undefined : selectedStatus,
        sumber: selectedSumber === "ALL" ? undefined : selectedSumber,
        jenis: activeJenis,
        q: search.trim() || undefined,
      });
    } catch (err) {
      setExportError(
        getApiErrorMessage(
          err,
          isTf
            ? "Gagal mengekspor data Pembayaran TF ke Excel."
            : "Gagal mengekspor data Pembayaran CN ke Excel.",
        ),
      );
    } finally {
      setIsExporting(false);
    }
  };

  const columns = useMemo<DataTableColumn<CnListItem>[]>(() => {
    const baseTail: DataTableColumn<CnListItem>[] = [
      {
        key: "total_cn",
        header: isTf ? "Total Transfer" : "Total",
        accessor: (r) => r.total_cn,
        align: "right",
        width: "145px",
        cell: (r) => (
          <span
            className={`font-mono text-xs font-bold ${
              r.total_cn < 0
                ? "text-red-600 dark:text-red-400"
                : "text-neutral-900 dark:text-neutral-100"
            }`}
          >
            {formatRupiah(r.total_cn)}
          </span>
        ),
      },
      {
        key: "total_terpakai",
        header: "Terpakai",
        accessor: (r) => r.total_terpakai ?? 0,
        align: "right",
        width: "135px",
        cell: (r) => (
          <div className="text-right font-mono text-xs text-neutral-700 dark:text-neutral-300">
            <div>{formatRupiah(r.total_terpakai ?? 0)}</div>
            {(r.total_dipesan ?? 0) > 0 && (
              <div className="text-[10px] text-amber-600 dark:text-amber-400">
                +{formatRupiah(r.total_dipesan ?? 0)} draf
              </div>
            )}
          </div>
        ),
      },
      {
        key: "sisa",
        header: "Sisa (Outstanding)",
        accessor: (r) => r.sisa ?? r.total_cn,
        align: "right",
        width: "145px",
        cell: (r) => (
          <span className="font-mono text-xs font-semibold text-neutral-900 dark:text-neutral-100">
            {formatRupiah(r.sisa ?? r.total_cn)}
          </span>
        ),
      },
      {
        key: "klaim",
        header: "Klaim",
        accessor: (r) => r.claim_summary[0]?.no_claim || "",
        width: "210px",
        cell: (r) => {
          const first = r.claim_summary[0]?.no_claim;
          if (!first) return <span className="text-xs text-neutral-400">—</span>;
          return (
            <div className="flex items-center gap-1.5 text-xs">
              <span className="rounded bg-neutral-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
                {r.jumlah_claim}
              </span>
              <span className="font-mono text-neutral-700 dark:text-neutral-300 truncate">
                {first}
              </span>
            </div>
          );
        },
      },
      {
        key: "selisih",
        header: "Selisih",
        accessor: (r) =>
          r.claim_summary.reduce((acc, item) => acc + (item.selisih || 0), 0),
        align: "right",
        width: "140px",
        cell: (r) => {
          const totalSelisih = r.claim_summary.reduce(
            (acc, item) => acc + (item.selisih || 0),
            0,
          );
          return (
            <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
              {formatRupiah(totalSelisih)}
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
      {
        key: "status_pembayaran",
        header: "Status Pembayaran",
        accessor: (r) => r.status_pembayaran ?? "",
        width: "150px",
        cell: (r) =>
          r.status_pembayaran ? (
            <StatusBadge status={r.status_pembayaran} />
          ) : (
            <span className="text-xs text-neutral-500">—</span>
          ),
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
              navigate(isTf ? `/cn/${r.id}?jenis=TF` : `/cn/${r.id}`);
            }}
            title="Lihat Detail"
          >
            <Eye className="size-4" />
          </Button>
        ),
      },
    ];

    const leadColumns: DataTableColumn<CnListItem>[] = [
      {
        key: "no_cn",
        header: isTf ? "No. Transfer" : "No. CN",
        primary: true,
        accessor: (r) => r.no_cn,
        width: "210px",
        cell: (r) => (
          <div className="flex items-center gap-1.5">
            <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {r.no_cn}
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
        key: "tgl_cn",
        header: isTf ? "Tgl Transfer" : "Tgl CN",
        accessor: (r) => r.tgl_cn || "-",
        width: "120px",
        cell: (r) => (
          <span className="text-xs text-neutral-600 dark:text-neutral-400">
            {r.tgl_cn || "-"}
          </span>
        ),
      },
    ];

    if (isTf) {
      leadColumns.push({
        key: "transfer_account",
        header: "No. Rekening",
        accessor: (r) => r.transfer_account || "",
        width: "170px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {r.transfer_account || "—"}
          </span>
        ),
      });
    }

    return [...leadColumns, ...baseTail];
  }, [isTf, navigate]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <PageHeader
          title={isTf ? "Pembayaran TF" : "Pembayaran CN"}
          description={
            isTf
              ? "Catat Pembayaran Transfer (TF) dari principal, alokasikan ke claim terkait, dan pantau status approval-nya."
              : "Catat Credit Note (CN) dari principal, alokasikan ke claim terkait, dan pantau status approval-nya."
          }
        />
        {(canExport || canWrite) && (
          <div className="flex flex-wrap items-center gap-2">
            {canExport && (
              <Button
                type="button"
                variant="outline"
                onClick={() => void handleExport()}
                disabled={isExporting}
                className="flex items-center gap-2 whitespace-nowrap"
              >
                <Download className="size-4" />
                <span>{isExporting ? "Mengekspor..." : "Export Excel"}</span>
              </Button>
            )}
            {canWrite && (
              <>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() =>
                    navigate(`/import?file_type=PEMBAYARAN_DCV&jenis=${activeJenis}`)
                  }
                  className="flex items-center gap-2 whitespace-nowrap"
                >
                  <FileSpreadsheet className="size-4" />
                  <span>Import Excel DCV</span>
                </Button>
                <Button
                  onClick={() => setIsCreateOpen(true)}
                  className="flex items-center gap-2 whitespace-nowrap"
                >
                  <Plus className="size-4" />
                  <span>{isTf ? "Input Transfer" : "Input CN"}</span>
                </Button>
              </>
            )}
          </div>
        )}
      </div>

      {exportError && (
        <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300">
          <AlertCircle className="size-4 shrink-0" />
          <span>{exportError}</span>
        </div>
      )}

      {/* Filter bar */}
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-neutral-200/80 bg-white p-3 dark:border-neutral-800 dark:bg-neutral-900">
        <div className="relative min-w-[220px] flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-neutral-400" />
          <Input
            placeholder={
              isTf
                ? "Cari nomor transfer atau rekening..."
                : "Cari nomor CN atau nomor lain..."
            }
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
          onChange={(e) => setSelectedStatus(e.target.value as CnStatus | "ALL" | "HIDDEN")}
          className="h-9 rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-700 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200"
        >
          <option value="ALL">Status (Semua)</option>
          <option value="DRAFT">Draf</option>
          <option value="SUBMITTED">Menunggu Approval</option>
          <option value="APPROVED">Disetujui</option>
          <option value="REJECTED">Ditolak</option>
          <option value="HIDDEN">Hidden (Habis)</option>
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
          {isTf ? "Memuat daftar Pembayaran Transfer..." : "Memuat daftar Credit Note..."}
        </div>
      ) : isError ? (
        <ErrorState
          message={
            error instanceof Error
              ? error.message
              : isTf
                ? "Gagal memuat daftar Pembayaran Transfer."
                : "Gagal memuat daftar Credit Note."
          }
          onRetry={() => refetch()}
        />
      ) : rows.length === 0 ? (
        <EmptyState
          title={isTf ? "Belum Ada Pembayaran Transfer" : "Belum Ada Credit Note"}
          description={
            isTf
              ? "Belum ada data Pembayaran Transfer yang sesuai filter. Klik Input Transfer untuk menambahkan."
              : "Belum ada data Credit Note yang sesuai filter. Klik Input CN untuk menambahkan."
          }
          action={
            canWrite ? (
              <Button
                onClick={() => setIsCreateOpen(true)}
                className="flex items-center gap-2 whitespace-nowrap"
              >
                <Plus className="size-4" />
                <span>{isTf ? "Input Transfer" : "Input CN"}</span>
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-2">
          <div className="rounded-xl border border-neutral-200 bg-white dark:border-neutral-800 dark:bg-neutral-900">
            <DataTable
              rows={rows}
              columns={columns}
              selectable={false}
              searchable={false}
              pageSize={Infinity}
              minWidth="1280px"
              onRowClick={(r) => navigate(isTf ? `/cn/${r.id}?jenis=TF` : `/cn/${r.id}`)}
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

      <CnCreateModal
        isOpen={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        onSuccess={() => refetch()}
        defaultJenis={activeJenis}
      />
    </div>
  );
}
