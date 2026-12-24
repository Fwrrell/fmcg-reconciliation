import { useMemo, useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Edit2, ExternalLink, Info, Layers, Receipt, ShieldCheck } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorState } from "@/components/common/ErrorState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/easyui/skeleton";
import { MasterPromoModal } from "@/components/master-promo/MasterPromoModal";
import { getMasterPromoDetail } from "@/services/promo";
import { PROMO_TYPE_LABEL } from "@/types/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";
import { can, roleFor } from "@/lib/permissions";

function formatRp(val: number | null | undefined): string {
  if (val == null) return "–";
  return `Rp ${val.toLocaleString("id-ID")}`;
}

export default function MasterPromoDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";
  const divisions = useAuthStore((state) => state.divisions);
  const role = roleFor(divisions, divisionId);
  const canManage = can(role, "master.write");
  const [editOpen, setEditOpen] = useState(false);

  const query = useQuery({
    queryKey: ["master-promo-detail", id],
    enabled: Boolean(id),
    queryFn: () => getMasterPromoDetail(id!),
  });

  const detail = query.data;

  const badgeToneClass = (status: string, isHidden: boolean) => {
    if (isHidden) {
      return "border-neutral-300 bg-neutral-100 text-neutral-700 hover:bg-neutral-200 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200";
    }
    if (status === "APPROVED") {
      return "border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200";
    }
    if (status === "SUBMITTED") {
      return "border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200";
    }
    if (status === "REJECTED" || status === "CANCELLED") {
      return "border-red-300 bg-red-50 text-red-700 hover:bg-red-100 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300";
    }
    return "border-line bg-panel text-ink-12 hover:bg-neutral-100 dark:hover:bg-neutral-800";
  };

  const periodeLabel = useMemo(() => {
    if (!detail) return "–";
    if (detail.periode_month) return detail.periode_month;
    if (detail.periode_start && detail.periode_end) {
      return `${detail.periode_start.slice(0, 10)} s/d ${detail.periode_end.slice(0, 10)}`;
    }
    return detail.periode_type === "MONTH" ? "Bulanan" : "Rentang Tanggal";
  }, [detail]);

  if (query.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-12 w-72" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-56 w-full" />
      </div>
    );
  }

  if (query.isError || !detail) {
    return (
      <ErrorState
        message={getApiErrorMessage(query.error, "Gagal memuat detail master promo.")}
        onRetry={() => void query.refetch()}
      />
    );
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={`${detail.kode_promo} — ${detail.nama_promo}`}
        description="Ringkasan batas budget, kuota Realisasi vs Klaim, dan relasi transaksi terkait."
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge status={detail.visibility_status || detail.status || "DRAFT"} />
            {canManage && (
              <Button
                type="button"
                variant="outline"
                onClick={() => setEditOpen(true)}
                className="whitespace-nowrap"
              >
                <Edit2 className="mr-1.5 size-4" />
                Edit Aturan &amp; Budget
              </Button>
            )}
            <Button
              type="button"
              variant="outline"
              onClick={() => navigate("/promo/master")}
              className="whitespace-nowrap"
            >
              <ArrowLeft className="mr-1.5 size-4" />
              Kembali ke Master Promo
            </Button>
          </div>
        }
      />

      {detail.is_hidden && (
        <div className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50/70 p-3.5 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
          <Info className="mt-0.5 size-4 shrink-0" />
          <div>
            <span className="font-semibold">Status Hidden (Habis):</span> Kuota Realisasi dan Klaim pada program ini sudah habis terpakai. Data tetap tersimpan untuk tracking, pencarian kode, dan export laporan.
          </div>
        </div>
      )}

      {/* Program Metadata & Quota Summary */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-line bg-panel p-4">
          <p className="text-xs text-ink-9">Informasi Program</p>
          <p className="mt-1 font-semibold text-ink-12">
            {PROMO_TYPE_LABEL[detail.jenis_promo] ?? detail.jenis_promo}
          </p>
          <p className="mt-1 text-xs text-ink-10">Periode: {periodeLabel}</p>
          <p className="mt-1 text-xs text-ink-10">
            Entri: {detail.entri_count ?? 0}/
            {detail.allow_multi_entri ? (detail.max_entri == null ? "∞" : detail.max_entri) : 1}{" "}
            {detail.allow_multi_entri ? "(Multi-Entri Aktif)" : "(1 Entri Saja)"}
          </p>
        </div>

        <div className="rounded-xl border border-line bg-panel p-4">
          <p className="text-xs text-ink-9">Batas Budget (DPP)</p>
          <p className="mt-1 text-lg font-bold tabular-nums text-ink-12">
            {(detail.budget_dpp ?? detail.budget_gross) == null
              ? "Tanpa Batas"
              : formatRp(detail.budget_dpp ?? detail.budget_gross)}
          </p>
          <p className="mt-1 text-xs text-ink-10">
            Budget Gross: {formatRp(detail.budget_gross)} ·{" "}
            {detail.is_budget_locked ? "Budget Tetap" : "Akumulasi Entri"}
          </p>
        </div>

        <div className="rounded-xl border border-line bg-panel p-4">
          <p className="text-xs text-ink-9">Kuota Realisasi & Entri</p>
          <p className="mt-1 text-lg font-bold tabular-nums text-ink-12">
            {detail.budget_remaining == null
              ? `Terpakai ${formatRp(detail.budget_used)}`
              : `Sisa ${formatRp(detail.budget_remaining)}`}
          </p>
          <p className="mt-1 text-xs text-ink-10">
            Terpakai: {formatRp(detail.budget_used)} ({detail.entri_count ?? 0} entri aktif)
          </p>
        </div>

        <div className="rounded-xl border border-line bg-panel p-4">
          <p className="text-xs text-ink-9">Kuota Klaim Principal</p>
          <p className="mt-1 text-lg font-bold tabular-nums text-ink-12">
            {detail.claim_remaining == null
              ? `Terklaim ${formatRp(detail.claim_used)}`
              : `Sisa ${formatRp(detail.claim_remaining)}`}
          </p>
          <p className="mt-1 text-xs text-ink-10">
            Sudah Diklaim: {formatRp(detail.claim_used)}
          </p>
        </div>
      </div>

      {/* Clickable Allocation Badges: Realisasi & Claim */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-line bg-panel p-5">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Layers className="size-4 text-ink-10" />
              <h2 className="text-sm font-semibold text-ink-12">
                Alokasi ke Realisasi ({detail.realisasi_allocations.length})
              </h2>
            </div>
          </div>
          {detail.realisasi_allocations.length === 0 ? (
            <p className="text-xs text-ink-9">
              Belum ada dokumen Realisasi yang menggunakan promo ini.
            </p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {detail.realisasi_allocations.map((item) => (
                <Link
                  key={item.id}
                  to={`/realisasi/${item.id}`}
                  className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${badgeToneClass(item.status, item.is_hidden)}`}
                >
                  <span className="font-mono font-semibold">{item.no_dokumen}</span>
                  <span>·</span>
                  <span className="tabular-nums">{formatRp(item.nominal)}</span>
                  <span className="rounded border border-current/20 px-1.5 py-0.5 text-[10px]">
                    {item.visibility_status}
                  </span>
                  <ExternalLink className="size-3 opacity-70" />
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-line bg-panel p-5">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <ShieldCheck className="size-4 text-ink-10" />
              <h2 className="text-sm font-semibold text-ink-12">
                Alokasi ke Klaim Principal ({detail.claim_allocations.length})
              </h2>
            </div>
          </div>
          {detail.claim_allocations.length === 0 ? (
            <p className="text-xs text-ink-9">
              Belum ada Klaim Principal yang menggunakan promo ini.
            </p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {detail.claim_allocations.map((item) => (
                <Link
                  key={item.id}
                  to={`/claim/${item.id}`}
                  className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${badgeToneClass(item.status, item.is_hidden)}`}
                >
                  <span className="font-mono font-semibold">{item.no_claim}</span>
                  <span>·</span>
                  <span className="tabular-nums">{formatRp(item.nominal)}</span>
                  <span className="rounded border border-current/20 px-1.5 py-0.5 text-[10px]">
                    {item.visibility_status}
                  </span>
                  <ExternalLink className="size-3 opacity-70" />
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Linked Entri Promo List */}
      <div className="rounded-xl border border-line bg-panel p-5">
        <div className="mb-3 flex items-center gap-2">
          <Receipt className="size-4 text-ink-10" />
          <h2 className="text-sm font-semibold text-ink-12">
            Daftar Entri Promo / Kwitansi ({detail.entri_list.length})
          </h2>
        </div>
        {detail.entri_list.length === 0 ? (
          <p className="text-xs text-ink-9">
            Belum ada kwitansi/entri yang tercatat untuk promo ini.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-ink-9">
                <tr>
                  <th className="py-2 pr-3 font-medium">No Dokumen</th>
                  <th className="py-2 pr-3 font-medium">Outlet</th>
                  <th className="py-2 pr-3 font-medium">Sumber</th>
                  <th className="py-2 pr-3 font-medium text-right">Nominal</th>
                  <th className="py-2 pr-3 font-medium">Status</th>
                  <th className="py-2 font-medium text-right">Detail</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {detail.entri_list.map((entri) => (
                  <tr key={entri.id}>
                    <td className="py-2.5 pr-3 font-mono font-medium text-ink-12">
                      {entri.no_dokumen || "–"}
                    </td>
                    <td className="py-2.5 pr-3 text-ink-11">{entri.outlet_name || "–"}</td>
                    <td className="py-2.5 pr-3 text-ink-10">{entri.source}</td>
                    <td className="py-2.5 pr-3 text-right tabular-nums font-medium text-ink-12">
                      {formatRp(entri.nominal)}
                    </td>
                    <td className="py-2.5 pr-3">
                      <StatusBadge status={entri.visibility_status || entri.status} />
                    </td>
                    <td className="py-2.5 text-right">
                      <Link
                        to={`/promo/entri/${entri.id}`}
                        className="inline-flex items-center gap-1 text-primary hover:underline"
                      >
                        Lihat
                        <ExternalLink className="size-3" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {canManage && (
        <MasterPromoModal
          open={editOpen}
          onClose={() => setEditOpen(false)}
          divisionId={detail.division_id}
          promo={detail}
          onSuccess={() => void query.refetch()}
        />
      )}
    </div>
  );
}
