import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Download, Plus, RefreshCw, Search } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { Skeleton } from "@/components/easyui/skeleton";
import { Button } from "@/components/ui/button";
import { AnimatedTabs, type TabItem } from "@/components/ui/animated-tabs";
import { Input } from "@/components/ui/form";
import { PROMO_TYPE_OPTIONS, formatRupiah } from "@/lib/promo";
import {
  downloadPromoExport,
  getApiErrorMessage,
  listPromoEntries,
  type PromoEntryList,
  type PromoEntryRow,
} from "@/services/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { usePromoStore } from "@/store/usePromoStore";

const STATUS_FILTERS = [
  { value: "", label: "Semua" },
  { value: "SUBMITTED", label: "Menunggu" },
  { value: "APPROVED", label: "Disetujui" },
  { value: "DRAFT", label: "Draf" },
  { value: "REJECTED", label: "Ditolak" },
  { value: "HIDDEN", label: "Hidden (Realisasi)" },
];

function formatDateTime(value: string | null) {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("id-ID", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatCompactDate(value: string | null) {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const dd = String(date.getDate()).padStart(2, "0");
  const mm = String(date.getMonth() + 1).padStart(2, "0");
  const yy = String(date.getFullYear()).slice(-2);
  return `${dd}/${mm}/${yy}`;
}

const PROMO_TYPE_LABEL_MAP = Object.fromEntries(
  PROMO_TYPE_OPTIONS.map((opt) => [opt.value, opt.label]),
) as Record<string, string>;

export default function EntriPromoPage() {
  const navigate = useNavigate();
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";
  const divisions = useAuthStore((state) => state.divisions);
  const openEntriPromoModal = usePromoStore((state) => state.openEntriPromoModal);

  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [list, setList] = useState<PromoEntryList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const activeDivision = divisions.find((d) => d.id === divisionId);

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
      setError(getApiErrorMessage(err, "Gagal memuat data entri."));
    } finally {
      setLoading(false);
    }
  }, [divisionId, status, keyword, page]);

  useEffect(() => {
    void load();
  }, [load]);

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
        cell: (r) => (
          <span
            className="tabular whitespace-nowrap text-xs text-neutral-500"
            title={formatDateTime(r.created_at)}
          >
            {formatCompactDate(r.created_at)}
          </span>
        ),
        width: "84px",
      },
      {
        key: "kode_promo",
        header: "Kode Promo",
        accessor: (r) => r.kode_promo,
        primary: true,
        cell: (r) => (
          <span
            className="block truncate font-mono text-xs font-semibold text-neutral-900 dark:text-neutral-100"
            title={r.kode_promo}
          >
            {r.kode_promo}
          </span>
        ),
        width: "minmax(110px, 0.9fr)",
      },
      {
        key: "nama_promo",
        header: "Nama Promo",
        multiline: true,
        accessor: (r) => r.nama_promo,
        cell: (r) => {
          const jenisLabel =
            PROMO_TYPE_LABEL_MAP[r.jenis_promo] ??
            r.jenis_promo.toLowerCase().replaceAll("_", " ");
          const subtitle = `${jenisLabel} · ${r.periode ?? "–"}`;
          return (
            <div className="min-w-0 max-w-full">
              <p
                className="truncate font-medium text-neutral-900 dark:text-neutral-100"
                title={r.nama_promo}
              >
                {r.nama_promo}
              </p>
              <p
                className="truncate text-[11px] text-neutral-500 dark:text-neutral-400"
                title={subtitle}
              >
                {subtitle}
              </p>
            </div>
          );
        },
        width: "minmax(180px, 1.5fr)",
      },
      {
        key: "outlet_name",
        header: "Outlet",
        accessor: (r) => r.outlet_name ?? "-",
        cell: (r) => (
          <span
            className="block truncate text-neutral-600 dark:text-neutral-400"
            title={r.outlet_name ?? undefined}
          >
            {r.outlet_name ?? "–"}
          </span>
        ),
        width: "minmax(100px, 0.95fr)",
      },
      {
        key: "nominal",
        header: "Nominal",
        align: "right",
        accessor: (r) => r.nominal,
        cell: (r) => (
          <span className="tabular whitespace-nowrap font-medium text-neutral-900 dark:text-neutral-100">
            {formatRupiah(r.nominal)}
          </span>
        ),
        width: "135px",
      },
      {
        key: "outstanding_amount",
        header: "Sisa / Terpakai",
        align: "right",
        multiline: true,
        accessor: (r) => r.outstanding_amount ?? r.nominal,
        cell: (r) => {
          const realized = r.realized_amount ?? 0;
          const directClaim = r.direct_claimed_amount ?? 0;
          const used = realized + directClaim;
          const rem = r.outstanding_amount ?? r.nominal;
          const detailTitle =
            used > 0
              ? [
                  realized > 0 ? `Realisasi: ${formatRupiah(realized)}` : "",
                  directClaim > 0 ? `Claim Langsung: ${formatRupiah(directClaim)}` : "",
                ]
                  .filter(Boolean)
                  .join(" · ")
              : undefined;
          return (
            <div className="text-right tabular whitespace-nowrap" title={detailTitle}>
              <div
                className={`font-semibold ${
                  rem <= 0
                    ? "text-neutral-400"
                    : "text-emerald-700 dark:text-emerald-400"
                }`}
              >
                {formatRupiah(rem)}
              </div>
              <div className="text-[11px] text-neutral-500 dark:text-neutral-400">
                Terpakai {formatRupiah(used)}
              </div>
            </div>
          );
        },
        width: "160px",
      },
      {
        key: "status",
        header: "Status",
        align: "right",
        accessor: (r) => r.visibility_status || r.status,
        cell: (r) => (
          <span title={r.reject_reason ?? undefined} className="whitespace-nowrap">
            <StatusBadge status={r.visibility_status || r.status} />
          </span>
        ),
        width: "120px",
      },
    ],
    []
  );

  return (
    <div>
      <PageHeader
        title="Entri Promo"
        description={`Kelola dan pantau seluruh data pengajuan promo di divisi ${activeDivision?.label ?? "aktif"}.`}
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={handleExport}
              leftIcon={<Download className="size-4" />}
            >
              Export
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={openEntriPromoModal}
              leftIcon={<Plus className="size-4" />}
            >
              Mulai Entri
            </Button>
          </div>
        }
      />

      <div className="space-y-4 pb-6">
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

          <div className="flex items-center gap-2">
            <div className="w-72">
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Cari kode / nama / outlet…"
                leftIcon={<Search className="h-4 w-4 text-neutral-400" />}
              />
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              leftIcon={<RefreshCw className="size-3.5" />}
              aria-label="Muat ulang"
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

        {loading ? (
          <div className="rounded-2xl border border-neutral-200/70 bg-white p-6 dark:border-neutral-800/70 dark:bg-neutral-900">
            <Skeleton className="h-10 w-full mb-4" />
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
              minWidth="890px"
              onRowClick={(row) => navigate(`/promo/entri/${row.id}`, { state: { row } })}
              emptyState={
                <div className="py-12 text-center">
                  <p className="text-sm font-medium text-neutral-900 dark:text-neutral-100">
                    Tidak ada entri promo yang cocok
                  </p>
                  <p className="mt-1 text-xs text-neutral-500">
                    {keyword || status
                      ? "Ubah kata kunci pencarian atau tab filter di atas."
                      : "Belum ada entri promo di divisi ini. Klik 'Mulai Entri' untuk menambahkan."}
                  </p>
                </div>
              }
            />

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
    </div>
  );
}
