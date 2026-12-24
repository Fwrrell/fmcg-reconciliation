import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Edit2, Eye, Plus, Search } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { Skeleton } from "@/components/easyui/skeleton";
import { Input } from "@/components/ui/form";
import { Button } from "@/components/ui/button";
import { searchMasterPromos } from "@/services/promo";
import { PROMO_TYPES, PROMO_TYPE_LABEL, type MasterPromo as MasterPromoRow } from "@/types/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";
import { can, roleFor } from "@/lib/permissions";
import { MasterPromoModal } from "@/components/master-promo/MasterPromoModal";

function formatRp(val: number | null | undefined): string {
  if (val == null) return "–";
  return `Rp ${val.toLocaleString("id-ID")}`;
}

export default function MasterPromoListPage() {
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";
  const divisions = useAuthStore((state) => state.divisions);
  const role = roleFor(divisions, divisionId);
  const canManage = can(role, "master.write");

  const [search, setSearch] = useState("");
  const [keyword, setKeyword] = useState("");
  const [statusFilter, setStatusFilter] = useState("ACTIVE");
  const [jenisFilter, setJenisFilter] = useState("");

  const [modalOpen, setModalOpen] = useState(false);
  const [selectedPromo, setSelectedPromo] = useState<MasterPromoRow | null>(null);

  const query = useQuery({
    queryKey: ["master-promo-list", divisionId, keyword, statusFilter, jenisFilter],
    enabled: Boolean(divisionId),
    queryFn: () =>
      searchMasterPromos(divisionId, keyword, {
        status: statusFilter === "ACTIVE" ? undefined : statusFilter,
        jenis: jenisFilter || undefined,
        size: 100,
      }),
  });

  const rows = query.data ?? [];

  const handleEdit = (promo: MasterPromoRow) => {
    setSelectedPromo(promo);
    setModalOpen(true);
  };

  const handleCreate = () => {
    setSelectedPromo(null);
    setModalOpen(true);
  };

  const columns = useMemo<DataTableColumn<MasterPromoRow>[]>(
    () => [
      {
        key: "kode_promo",
        header: "Kode",
        accessor: (r) => r.kode_promo,
        primary: true,
        cell: (r) => (
          <Link
            to={`/promo/master/${r.id}`}
            className="font-mono text-xs font-semibold text-primary hover:underline"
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
          <div className="min-w-0">
            <p className="truncate font-medium text-ink-12" title={r.nama_promo}>
              {r.nama_promo}
            </p>
            <p className="text-[11px] text-ink-9">
              {PROMO_TYPE_LABEL[r.jenis_promo] ?? r.jenis_promo} ·{" "}
              {r.periode_month || (r.periode_type === "MONTH" ? "Bulanan" : "Rentang")}
            </p>
            <p className="mt-0.5 text-[10px] text-ink-9">
              Entri: {r.entri_count ?? 0}/
              {r.allow_multi_entri ? (r.max_entri == null ? "∞" : r.max_entri) : 1}
              {r.allow_multi_entri ? " (Multi-Entri)" : ""} ·{" "}
              {r.is_budget_locked ? "Budget Tetap" : "Akumulasi Entri"}
            </p>
          </div>
        ),
        width: "2fr",
      },
      {
        key: "budget_dpp",
        header: "Budget (DPP)",
        align: "right",
        multiline: true,
        accessor: (r) => r.budget_dpp ?? r.budget_gross ?? 0,
        cell: (r) => {
          const cap = r.budget_dpp ?? r.budget_gross;
          return (
            <div className="text-right tabular-nums whitespace-nowrap">
              <p className="font-medium text-ink-12">
                {cap == null ? "Tanpa Batas" : formatRp(cap)}
              </p>
              {r.budget_gross != null && r.budget_dpp != null && r.budget_gross !== r.budget_dpp && (
                <p className="text-[11px] text-ink-9">Gross {formatRp(r.budget_gross)}</p>
              )}
            </div>
          );
        },
        width: "160px",
      },
      {
        key: "realisasi_quota",
        header: "Terpakai / Sisa Realisasi",
        align: "right",
        multiline: true,
        accessor: (r) => r.budget_remaining ?? r.budget_used ?? 0,
        cell: (r) => (
          <div className="text-right tabular-nums whitespace-nowrap">
            <p className="font-semibold text-ink-12">
              {r.budget_remaining == null ? "–" : formatRp(r.budget_remaining)}
            </p>
            <p className="text-[11px] text-ink-9">Terpakai {formatRp(r.budget_used ?? 0)}</p>
          </div>
        ),
        width: "180px",
      },
      {
        key: "claim_quota",
        header: "Terklaim / Sisa Claim",
        align: "right",
        multiline: true,
        accessor: (r) => r.claim_remaining ?? r.claim_used ?? 0,
        cell: (r) => (
          <div className="text-right tabular-nums whitespace-nowrap">
            <p className="font-semibold text-ink-12">
              {r.claim_remaining == null ? "–" : formatRp(r.claim_remaining)}
            </p>
            <p className="text-[11px] text-ink-9">Terklaim {formatRp(r.claim_used ?? 0)}</p>
          </div>
        ),
        width: "175px",
      },
      {
        key: "status",
        header: "Status",
        accessor: (r) => r.visibility_status || r.status || "DRAFT",
        cell: (r) => (
          <StatusBadge status={r.visibility_status || r.status || "DRAFT"} />
        ),
        width: "130px",
      },
      {
        key: "actions",
        header: "Aksi",
        align: "right",
        cell: (r) => (
          <div className="flex items-center justify-end gap-1">
            <Link
              to={`/promo/master/${r.id}`}
              className="inline-flex h-7 items-center rounded-md px-2 text-xs font-medium text-ink-11 hover:bg-neutral-100 hover:text-ink-12 dark:hover:bg-neutral-800 whitespace-nowrap"
            >
              <Eye className="mr-1 size-3.5" />
              Detail
            </Link>
            {canManage && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => handleEdit(r)}
                className="h-7 px-2 text-xs text-ink-11 hover:text-ink-12 whitespace-nowrap"
              >
                <Edit2 className="mr-1 size-3.5" />
                Edit
              </Button>
            )}
          </div>
        ),
        width: "140px",
      },
    ],
    [canManage]
  );

  return (
    <div className="space-y-4">
      <PageHeader
        title="Master Promo"
        description="Daftar kode, batas budget, serta outstanding Realisasi dan Klaim pada divisi aktif."
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="h-9 rounded-lg border border-line bg-panel px-2.5 text-xs text-ink-12 outline-none"
            >
              <option value="ACTIVE">Aktif / Tersedia</option>
              <option value="HIDDEN">Hidden (Habis)</option>
              <option value="APPROVED">Approved</option>
              <option value="DRAFT">Draft</option>
            </select>

            <select
              value={jenisFilter}
              onChange={(e) => setJenisFilter(e.target.value)}
              className="h-9 rounded-lg border border-line bg-panel px-2.5 text-xs text-ink-12 outline-none"
            >
              <option value="">Semua Jenis</option>
              {PROMO_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>

            <div className="w-60">
              <Input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") setKeyword(search.trim());
                }}
                placeholder="Cari kode / nama promo…"
                leftIcon={<Search className="size-4 text-neutral-400" />}
              />
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setKeyword(search.trim())}
              className="h-9 whitespace-nowrap"
            >
              Cari
            </Button>
            {canManage && (
              <Button
                type="button"
                variant="default"
                onClick={handleCreate}
                className="whitespace-nowrap"
              >
                <Plus className="mr-1.5 size-4" />
                Tambah Master Promo
              </Button>
            )}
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
            description="Kode promo yang saldonya habis otomatis masuk filter Hidden (Habis) dan masih bisa dicari melalui kotak pencarian."
            action={
              canManage ? (
                <Button
                  type="button"
                  variant="outline"
                  onClick={handleCreate}
                  className="whitespace-nowrap"
                >
                  <Plus className="mr-1.5 size-4" />
                  Tambah Master Promo Baru
                </Button>
              ) : undefined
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
            minWidth="1360px"
          />
        </div>
      )}

      {/* Modal create / edit */}
      <MasterPromoModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        divisionId={divisionId}
        promo={selectedPromo}
        onSuccess={() => {
          void query.refetch();
        }}
      />
    </div>
  );
}
