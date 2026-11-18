import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { Skeleton } from "@/components/easyui/skeleton";
import { Input } from "@/components/ui/form";
import { searchMasterPromos } from "@/services/promo";
import { PROMO_TYPE_LABEL, type MasterPromo as MasterPromoRow } from "@/types/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

export default function MasterPromoListPage() {
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";
  const [search, setSearch] = useState("");
  const [keyword, setKeyword] = useState("");

  const query = useQuery({
    queryKey: ["master-promo-list", divisionId, keyword],
    enabled: Boolean(divisionId),
    queryFn: () => searchMasterPromos(divisionId, keyword),
  });

  const rows = query.data ?? [];

  const columns = useMemo<DataTableColumn<MasterPromoRow>[]>(
    () => [
      {
        key: "kode_promo",
        header: "Kode",
        accessor: (r) => r.kode_promo,
        primary: true,
        cell: (r) => (
          <span className="font-mono text-xs font-semibold text-neutral-900 dark:text-neutral-100">
            {r.kode_promo}
          </span>
        ),
        width: "160px",
      },
      {
        key: "nama_promo",
        header: "Nama Promo",
        accessor: (r) => r.nama_promo,
        cell: (r) => (
          <span className="block truncate max-w-[280px]" title={r.nama_promo}>
            {r.nama_promo}
          </span>
        ),
        width: "2fr",
      },
      {
        key: "jenis_promo",
        header: "Jenis",
        accessor: (r) => r.jenis_promo,
        cell: (r) => (
          <span className="text-neutral-600 dark:text-neutral-400">
            {PROMO_TYPE_LABEL[r.jenis_promo] ?? r.jenis_promo}
          </span>
        ),
        width: "140px",
      },
      {
        key: "periode_type",
        header: "Tipe Periode",
        accessor: (r) => r.periode_type,
        cell: (r) => (
          <span className="text-neutral-600 dark:text-neutral-400">
            {r.periode_type === "MONTH" ? "Bulanan" : "Rentang"}
          </span>
        ),
        width: "130px",
      },
      {
        key: "budget_dpp",
        header: "Budget DPP",
        align: "right",
        accessor: (r) => r.budget_dpp ?? 0,
        cell: (r) => (
          <span className="tabular font-medium text-neutral-900 dark:text-neutral-100">
            {r.budget_dpp == null ? "–" : `Rp ${r.budget_dpp.toLocaleString("id-ID")}`}
          </span>
        ),
        width: "150px",
      },
    ],
    []
  );

  return (
    <div>
      <PageHeader
        title="Master Promo"
        description="Kode promo yang sudah tercatat di divisi aktif. Pencarian memakai endpoint master yang sudah ada."
        actions={
          <div className="w-64">
            <Input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") setKeyword(search.trim());
              }}
              placeholder="Cari kode atau nama promo…"
              leftIcon={<Search className="size-4 text-neutral-400" />}
            />
          </div>
        }
      />

      {query.isError ? (
        <ErrorState
          message={getApiErrorMessage(query.error, "Gagal memuat master promo.")}
          onRetry={() => void query.refetch()}
        />
      ) : query.isLoading ? (
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-6 dark:border-neutral-800/70 dark:bg-neutral-900">
          <Skeleton className="h-10 w-full mb-4" />
          <Skeleton className="h-12 w-full mb-2" />
          <Skeleton className="h-12 w-full mb-2" />
          <Skeleton className="h-12 w-full" />
        </div>
      ) : rows.length === 0 ? (
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-12 text-center dark:border-neutral-800/70 dark:bg-neutral-900">
          <EmptyState
            title="Belum ada promo yang cocok"
            description="Kode promo tercatat otomatis saat entri promo disubmit. Coba gunakan kata kunci pencarian lain."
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
    </div>
  );
}
