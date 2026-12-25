import { useState, useMemo } from "react";
import { Link, useParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  CheckCircle2,
  XCircle,
  Send,
  AlertCircle,
  Info,
  Building,
  Pencil,
  FileText,
  ExternalLink,
} from "lucide-react";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { ErrorState } from "@/components/common/ErrorState";
import {
  getRealisasiDetail,
  submitRealisasi,
  approveRealisasi,
  rejectRealisasi,
  voidRealisasi,
} from "@/services/realisasi";
import type { RealisasiBaris } from "@/types/finance";
import { formatRupiah } from "@/lib/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { getApiErrorMessage } from "@/lib/errors";
import { useRole } from "@/app/guards";
import { can } from "@/lib/permissions";
import { RealisasiCreateModal } from "./RealisasiCreateModal";
import { RealisasiNdModal } from "./RealisasiNdModal";

export default function RealisasiDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const currentUser = useAuthStore((s) => s.user);

  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [rejectPromptOpen, setRejectPromptOpen] = useState(false);
  const [rejectCatatan, setRejectCatatan] = useState("");
  const [voidPromptOpen, setVoidPromptOpen] = useState(false);
  const [voidReason, setVoidReason] = useState("");
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isNdModalOpen, setIsNdModalOpen] = useState(false);

  const { data: realisasi, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["realisasi-detail", id],
    queryFn: () => getRealisasiDetail(id || ""),
    enabled: Boolean(id),
  });

  const isMaker = Boolean(currentUser?.id && realisasi?.created_by === currentUser.id);
  const role = useRole();
  const canApprove = Boolean(
    role === "ADMIN" || role === "APPROVER" || role === "SUPERADMIN" || currentUser?.is_admin
  );

  const handleSubmit = async () => {
    if (!id) return;
    setActionError(null);
    setIsSubmitting(true);
    try {
      await submitRealisasi(id);
      setActionSuccess("Realisasi berhasil diajukan untuk review (SUBMITTED).");
      refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal mengajukan realisasi."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleApprove = async () => {
    if (!id) return;
    setActionError(null);
    setIsSubmitting(true);
    try {
      await approveRealisasi(id);
      setActionSuccess("Realisasi berhasil disetujui (APPROVED).");
      refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menyetujui realisasi."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleReject = async () => {
    if (!id || !rejectCatatan.trim()) return;
    setActionError(null);
    setIsSubmitting(true);
    try {
      await rejectRealisasi(id, rejectCatatan.trim());
      setActionSuccess("Realisasi telah ditolak.");
      setRejectPromptOpen(false);
      refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menolak realisasi."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleVoid = async () => {
    if (!id || voidReason.trim().length < 5) return;
    setActionError(null);
    setIsSubmitting(true);
    try {
      await voidRealisasi(id, voidReason.trim());
      setActionSuccess("Realisasi berhasil dibatalkan (CANCELLED).");
      setVoidPromptOpen(false);
      setVoidReason("");
      refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal membatalkan realisasi."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const columns = useMemo<DataTableColumn<RealisasiBaris>[]>(
    () => [
      {
        key: "no_invoice",
        header: "No Invoice",
        primary: true,
        accessor: (r) => r.no_invoice || "-",
        width: "160px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {r.no_invoice || "-"}
          </span>
        ),
      },
      {
        key: "no_nd",
        header: "No. ND",
        accessor: (r) => r.no_nd || "-",
        width: "145px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {r.no_nd || "-"}
          </span>
        ),
      },
      {
        key: "tgl_invoice",
        header: "Tanggal Invoice",
        accessor: (r) => r.tgl_invoice || "-",
        width: "130px",
        cell: (r) => (
          <span className="text-xs text-neutral-600 dark:text-neutral-400">
            {r.tgl_invoice || "-"}
          </span>
        ),
      },
      {
        key: "outlet_name",
        header: "Outlet",
        accessor: (r) => r.outlet_name || "-",
        width: "200px",
        cell: (r) => (
          <div className="flex items-center gap-1.5">
            <Building className="size-3.5 text-neutral-400 shrink-0" />
            <span className="truncate text-xs font-medium text-neutral-900 dark:text-neutral-100">
              {r.outlet_name || "Tanpa Nama Outlet"}
            </span>
          </div>
        ),
      },
      {
        key: "nilai_realisasi",
        header: "Nilai Realisasi",
        accessor: (r) => r.nilai_realisasi,
        align: "right",
        width: "160px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {formatRupiah(r.nilai_realisasi)}
          </span>
        ),
      },
      {
        key: "nilai_pembanding",
        header: "Pembanding",
        accessor: (r) => r.nilai_pembanding ?? 0,
        align: "right",
        width: "150px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-600 dark:text-neutral-400">
            {r.nilai_pembanding !== null && r.nilai_pembanding !== undefined
              ? formatRupiah(r.nilai_pembanding)
              : "-"}
          </span>
        ),
      },
      {
        key: "selisih_pembanding",
        header: "Selisih",
        accessor: (r) => r.selisih_pembanding ?? 0,
        align: "right",
        width: "140px",
        cell: (r) => {
          if (r.nilai_pembanding === null || r.nilai_pembanding === undefined) {
            return <span className="text-xs text-neutral-400">-</span>;
          }
          const val = r.selisih_pembanding ?? 0;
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
    ],
    []
  );

  if (isLoading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <div className="text-xs text-neutral-500">Memuat rincian realisasi...</div>
      </div>
    );
  }

  if (isError || !realisasi) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" size="sm" onClick={() => navigate("/realisasi")}>
          <ArrowLeft className="mr-2 size-4" />
          Kembali ke Daftar Realisasi
        </Button>
        <ErrorState
          message={error instanceof Error ? error.message : "Data realisasi tidak dapat ditemukan."}
          onRetry={() => refetch()}
        />
      </div>
    );
  }

  const canEdit = realisasi.status === "DRAFT";
  const canEditNd = Boolean(
    can(role, "realisasi.write") && !realisasi.is_locked && realisasi.status !== "CANCELLED"
  );
  const hasPembanding = Boolean(
    realisasi.has_pembanding ??
      (realisasi.total_pembanding != null && realisasi.total_pembanding > 0)
  );

  return (
    <div className="space-y-6">
      {/* Top Breadcrumb & Actions */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate("/realisasi")}
            className="size-9 p-0"
          >
            <ArrowLeft className="size-5" />
          </Button>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-neutral-900 dark:text-white">
                {realisasi.kode_promo || "Realisasi Promo"}
              </h1>
              <StatusBadge status={realisasi.status} />
            </div>
            <p className="text-xs text-neutral-500">
              Periode {realisasi.periode_month} • {realisasi.nama_promo || "Realisasi Promo"}
            </p>
          </div>
        </div>

        {/* Action Buttons */}
        <div className="flex flex-wrap items-center gap-2">
          {canEditNd && (
            <Button
              variant="outline"
              onClick={() => setIsNdModalOpen(true)}
              className="flex items-center gap-2 shadow-xs"
            >
              <FileText className="size-4" />
              <span>Input / Edit ND</span>
            </Button>
          )}
          {canEdit && (
            <Button
              variant="outline"
              onClick={() => setIsEditOpen(true)}
              className="flex items-center gap-2 shadow-xs"
            >
              <Pencil className="size-4" />
              <span>Edit Draf</span>
            </Button>
          )}

          {realisasi.status === "DRAFT" && (
            <Button
              onClick={handleSubmit}
              disabled={isSubmitting}
              className="flex items-center gap-2 shadow-xs"
            >
              <Send className="size-4" />
              <span>Ajukan Persetujuan (Submit)</span>
            </Button>
          )}

          {realisasi.status === "SUBMITTED" && canApprove && (
            <>
              {isMaker && (
                <div className="flex items-center gap-1.5 rounded-lg bg-amber-50 px-3 py-1.5 text-xs text-amber-700 dark:bg-amber-950/30 dark:text-amber-300">
                  <Info className="size-4 shrink-0" />
                  <span>Anda pembuat draf ini (tidak dapat menyetujui milik sendiri).</span>
                </div>
              )}
              <Button
                variant="outline"
                onClick={() => setRejectPromptOpen(true)}
                disabled={isSubmitting || isMaker}
                className="flex items-center gap-2 border-danger-200 text-danger-700 hover:bg-danger-50 dark:border-danger-900/50 dark:text-danger-400"
              >
                <XCircle className="size-4" />
                <span>Tolak</span>
              </Button>
              <Button
                variant="default"
                onClick={handleApprove}
                disabled={isSubmitting || isMaker}
                className="flex items-center gap-2 bg-success-600 hover:bg-success-700"
              >
                <CheckCircle2 className="size-4" />
                <span>Setujui (Approve)</span>
              </Button>
            </>
          )}

          {(realisasi.status === "SUBMITTED" || realisasi.status === "APPROVED") && canApprove && (
            <Button
              variant="outline"
              onClick={() => {
                setVoidReason("");
                setVoidPromptOpen(true);
              }}
              disabled={isSubmitting || (realisasi.status === "SUBMITTED" && isMaker)}
              className="flex items-center gap-2 border-danger-200 text-danger-700 hover:bg-danger-50 dark:border-danger-900/50 dark:text-danger-400"
            >
              <XCircle className="size-4" />
              <span>Batalkan Realisasi</span>
            </Button>
          )}
        </div>
      </div>

      {actionError && (
        <div className="flex items-center gap-2 rounded-xl bg-danger-50 p-3 text-xs text-danger-700 dark:bg-danger-950/30 dark:text-danger-300">
          <AlertCircle className="size-4 shrink-0" />
          <span>{actionError}</span>
        </div>
      )}

      {actionSuccess && (
        <div className="flex items-center gap-2 rounded-xl bg-success-50 p-3 text-xs text-success-700 dark:bg-success-950/30 dark:text-success-300">
          <CheckCircle2 className="size-4 shrink-0" />
          <span>{actionSuccess}</span>
        </div>
      )}

      {realisasi.void_reason && (
        <div className="flex items-start gap-2 rounded-xl border border-danger-200 bg-danger-50 p-4 text-xs text-danger-800 dark:border-danger-900/50 dark:bg-danger-950/30 dark:text-danger-300">
          <AlertCircle className="mt-0.5 size-4 shrink-0 text-danger-600 dark:text-danger-400" />
          <div className="space-y-1">
            <div className="font-semibold text-danger-900 dark:text-danger-200">
              Realisasi Dibatalkan (Void)
            </div>
            <div>
              <span className="font-medium">Alasan: </span>
              {realisasi.void_reason}
            </div>
            {(realisasi.voided_by_name || realisasi.voided_at) && (
              <div className="text-[11px] text-danger-600 dark:text-danger-400">
                Dibatalkan oleh {realisasi.voided_by_name || "Pengguna"}
                {realisasi.voided_at &&
                  ` pada ${new Date(realisasi.voided_at).toLocaleString("id-ID")}`}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Header Info Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Tanggal Input</div>
          <div className="mt-1 text-sm font-semibold text-neutral-900 dark:text-white">
            {realisasi.tgl_input || "-"}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            Sumber:{" "}
            {realisasi.sumber === "KWITANSI" || realisasi.sumber === "ROLLUP_KWITANSI"
              ? "Kwitansi"
              : realisasi.sumber === "MANUAL"
              ? "Manual"
              : realisasi.sumber === "IMPORT"
              ? "Import"
              : realisasi.sumber === "LEGACY"
              ? "Legacy"
              : realisasi.sumber}
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Dibuat Oleh</div>
          <div className="mt-1 text-sm font-semibold text-neutral-900 dark:text-white">
            {realisasi.created_by_name || "Sistem"}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {realisasi.created_at ? new Date(realisasi.created_at).toLocaleDateString("id-ID") : "-"}
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Disetujui Oleh</div>
          <div className="mt-1 text-sm font-semibold text-neutral-900 dark:text-white">
            {realisasi.approved_by_name || "Belum disetujui"}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {realisasi.approved_at ? new Date(realisasi.approved_at).toLocaleDateString("id-ID") : "-"}
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Selisih Pembanding</div>
          <div
            className={`mt-1 font-mono text-xl font-bold ${
              !hasPembanding
                ? "text-neutral-400 dark:text-neutral-500"
                : realisasi.selisih === 0
                ? "text-success-600 dark:text-success-400"
                : "text-amber-600 dark:text-amber-400"
            }`}
          >
            {!hasPembanding ? "-" : formatRupiah(realisasi.selisih)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {realisasi.no_nd && (
              <span className="mr-1.5 font-mono font-semibold text-neutral-700 dark:text-neutral-300">
                ND: {realisasi.no_nd} •
              </span>
            )}
            {!hasPembanding
              ? "Belum ada pembanding"
              : realisasi.selisih === 0
              ? "Seimbang 100%"
              : `Pembanding ${formatRupiah(realisasi.total_pembanding ?? 0)}`}
          </div>
        </div>
      </div>

      {/* Financial Details Cards */}
      <div className="grid grid-cols-1 gap-3 rounded-xl border border-neutral-200/80 bg-white p-4 sm:grid-cols-3 dark:border-neutral-800 dark:bg-neutral-900">
        <div>
          <div className="text-[11px] font-medium text-neutral-500">Total Realisasi</div>
          <div className="mt-1 font-mono text-base font-bold text-neutral-900 dark:text-white">
            {formatRupiah(realisasi.total_bruto)}
          </div>
        </div>
        <div>
          <div className="text-[11px] font-medium text-neutral-500">Sudah Diklaim</div>
          <div className="mt-1 font-mono text-base font-semibold text-neutral-800 dark:text-neutral-200">
            {formatRupiah(realisasi.total_claimed ?? 0)}
          </div>
        </div>
        <div>
          <div className="text-[11px] font-medium text-neutral-500">Sisa Dapat Diklaim</div>
          <div className="mt-1 font-mono text-base font-bold text-primary-600 dark:text-primary-400">
            {formatRupiah(realisasi.claim_remaining ?? realisasi.total_bruto)}
          </div>
        </div>
      </div>

      {/* Program Terkait Section */}
      <div className="rounded-xl border border-neutral-200 bg-white p-5 dark:border-neutral-800 dark:bg-neutral-900">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-neutral-900 dark:text-white">
              Program Terkait ({realisasi.programs?.length || 0})
            </h2>
            <p className="text-xs text-neutral-500">
              Klik badge kode promo untuk membuka detail Master Promo, atau lihat Claim tertaut.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {realisasi.programs?.map((prog) => (
              <Link
                key={`badge-${prog.id}`}
                to={`/promo/master/${prog.promo_id}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-primary-300 bg-primary-50/70 px-2.5 py-1 text-xs font-semibold text-primary-800 hover:bg-primary-100 dark:border-primary-800 dark:bg-primary-950/40 dark:text-primary-200"
              >
                <span className="font-mono">{prog.kode_promo || "-"}</span>
                <span className="text-[11px] font-normal">({formatRupiah(prog.nominal)})</span>
                <ExternalLink className="size-3" />
              </Link>
            ))}
            {realisasi.claim_links?.map((cl) => (
              <Link
                key={`cl-${cl.id}`}
                to={`/claim/${cl.id}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50/70 px-2.5 py-1 text-xs font-semibold text-emerald-800 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200"
              >
                <span className="font-mono">Claim {cl.no_claim}</span>
                <span className="text-[11px] font-normal">({formatRupiah(cl.nominal)})</span>
                <ExternalLink className="size-3" />
              </Link>
            ))}
          </div>
        </div>

        {!realisasi.programs || realisasi.programs.length === 0 ? (
          <div className="rounded-lg border border-dashed border-neutral-200 p-4 text-center text-xs text-neutral-500 dark:border-neutral-800">
            Tidak ada program promo terhubung.
          </div>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-neutral-200/80 dark:border-neutral-800">
            <table className="w-full text-left text-xs">
              <thead className="bg-neutral-50 text-neutral-600 dark:bg-neutral-800/60 dark:text-neutral-300">
                <tr>
                  <th className="p-3">Kode Promo</th>
                  <th className="p-3">Nama Promo</th>
                  <th className="p-3 text-center">Status Program</th>
                  <th className="p-3 text-right">Nominal Realisasi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100 dark:divide-neutral-800">
                {realisasi.programs.map((prog) => (
                  <tr
                    key={prog.id}
                    className="hover:bg-neutral-50/50 dark:hover:bg-neutral-800/30"
                  >
                    <td className="p-3 font-mono font-bold text-neutral-900 dark:text-white">
                      {prog.kode_promo || "-"}
                    </td>
                    <td className="p-3 text-neutral-700 dark:text-neutral-300">
                      {prog.nama_promo || "-"}
                    </td>
                    <td className="p-3 text-center">
                      {prog.is_primary ? (
                        <span className="rounded-md bg-primary-50 px-2 py-0.5 text-[11px] font-medium text-primary-700 dark:bg-primary-950/50 dark:text-primary-300">
                          Program Utama
                        </span>
                      ) : (
                        <span className="rounded-md bg-neutral-100 px-2 py-0.5 text-[11px] font-medium text-neutral-600 dark:bg-neutral-800 dark:text-neutral-400">
                          Program Pendukung
                        </span>
                      )}
                    </td>
                    <td className="p-3 text-right font-mono font-semibold text-neutral-900 dark:text-white">
                      {formatRupiah(prog.nominal)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Multi ND Section */}
      {realisasi.nd_items && realisasi.nd_items.length > 0 && (
        <div className="rounded-xl border border-neutral-200 bg-white p-5 dark:border-neutral-800 dark:bg-neutral-900">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-neutral-900 dark:text-white">
                Daftar Nomor ND ({realisasi.nd_items.length})
              </h2>
              <p className="text-xs text-neutral-500">
                Rincian nomor ND dan nominal pembanding yang tercatat pada realisasi ini.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="rounded-lg bg-neutral-50 px-3 py-1.5 text-xs text-neutral-600 dark:bg-neutral-800 dark:text-neutral-300">
                Total Pembanding:{" "}
                <span className="font-mono font-semibold text-neutral-900 dark:text-white">
                  {hasPembanding ? formatRupiah(realisasi.total_pembanding ?? 0) : "-"}
                </span>
              </div>
              <div className="rounded-lg bg-neutral-50 px-3 py-1.5 text-xs text-neutral-600 dark:bg-neutral-800 dark:text-neutral-300">
                Total Pelunasan ND:{" "}
                <span className="font-mono font-semibold text-neutral-900 dark:text-white">
                  {realisasi.nd_items.some(
                    (item) =>
                      item.rupiah_pelunasan_nd !== null &&
                      item.rupiah_pelunasan_nd !== undefined
                  )
                    ? formatRupiah(realisasi.total_rupiah_pelunasan_nd ?? 0)
                    : "-"}
                </span>
              </div>
            </div>
          </div>
          <div className="overflow-x-auto rounded-lg border border-neutral-200/80 dark:border-neutral-800">
            <table className="w-full text-left text-xs">
              <thead className="bg-neutral-50 text-neutral-600 dark:bg-neutral-800/60 dark:text-neutral-300">
                <tr>
                  <th className="p-3">Nomor ND</th>
                  <th className="p-3 text-right">Nominal Pembanding (Rp)</th>
                  <th className="p-3">Nomor Faktur</th>
                  <th className="p-3">Tanggal Pelunasan ND</th>
                  <th className="p-3 text-right">Rupiah Pelunasan ND (Rp)</th>
                  <th className="p-3">Catatan</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100 dark:divide-neutral-800">
                {realisasi.nd_items.map((item, idx) => (
                  <tr
                    key={item.id || `${item.no_nd}-${idx}`}
                    className="hover:bg-neutral-50/50 dark:hover:bg-neutral-800/30"
                  >
                    <td className="p-3 font-mono font-semibold text-neutral-900 dark:text-white">
                      {item.no_nd}
                    </td>
                    <td className="p-3 text-right font-mono text-neutral-800 dark:text-neutral-200">
                      {item.nilai_pembanding !== null && item.nilai_pembanding !== undefined
                        ? formatRupiah(item.nilai_pembanding)
                        : "-"}
                    </td>
                    <td className="p-3 font-mono text-neutral-700 dark:text-neutral-300">
                      {item.nomor_faktur || "-"}
                    </td>
                    <td className="p-3 text-neutral-700 dark:text-neutral-300">
                      {item.tanggal_pelunasan_nd || "-"}
                    </td>
                    <td className="p-3 text-right font-mono text-neutral-800 dark:text-neutral-200">
                      {item.rupiah_pelunasan_nd !== null && item.rupiah_pelunasan_nd !== undefined
                        ? formatRupiah(item.rupiah_pelunasan_nd)
                        : "-"}
                    </td>
                    <td className="p-3 text-neutral-600 dark:text-neutral-400">
                      {item.catatan || "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Baris Table */}
      <div className="space-y-3 rounded-xl border border-neutral-200 bg-white p-5 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-base font-bold text-neutral-900 dark:text-white">
              Daftar Baris Realisasi ({realisasi.baris?.length || 0})
            </h2>
            <p className="text-xs text-neutral-500">
              Daftar transaksi realisasi beserta nomor ND, nilai pembanding, dan selisihnya.
            </p>
          </div>
          {canEditNd && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsNdModalOpen(true)}
              className="flex items-center gap-1.5 self-start sm:self-auto"
            >
              <FileText className="size-3.5" />
              <span>Input / Edit ND Pembanding</span>
            </Button>
          )}
        </div>

        <DataTable
          rows={realisasi.baris || []}
          columns={columns}
          selectable={false}
          searchable={false}
          pageSize={Infinity}
        />

        <div className="text-xs text-neutral-500">
          Menampilkan{" "}
          <span className="font-semibold text-neutral-800 dark:text-neutral-200">
            {realisasi.baris?.length || 0}
          </span>{" "}
          data
        </div>
      </div>

      {/* Reject Modal */}
      {rejectPromptOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-neutral-200 bg-white p-6 shadow-2xl dark:border-neutral-800 dark:bg-neutral-900">
            <h3 className="text-base font-bold text-neutral-900 dark:text-white">
              Tolak Realisasi Ini?
            </h3>
            <p className="mt-1 text-xs text-neutral-500">
              Tuliskan alasan penolakan agar pembuat dokumen dapat memperbaiki data atau nominalnya.
            </p>
            <textarea
              value={rejectCatatan}
              onChange={(e) => setRejectCatatan(e.target.value)}
              placeholder="Contoh: Nominal kwitansi tidak sesuai bukti fisik..."
              className="mt-3 w-full rounded-xl border border-neutral-200 p-3 text-xs dark:border-neutral-700 dark:bg-neutral-800 dark:text-white"
              rows={4}
            />
            <div className="mt-4 flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setRejectPromptOpen(false)}>
                Batal
              </Button>
              <Button
                variant="default"
                size="sm"
                onClick={handleReject}
                disabled={!rejectCatatan.trim() || isSubmitting}
                className="bg-danger-600 hover:bg-danger-700"
              >
                Konfirmasi Penolakan
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Void Modal */}
      {voidPromptOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-neutral-200 bg-white p-6 shadow-2xl dark:border-neutral-800 dark:bg-neutral-900">
            <h3 className="text-base font-bold text-neutral-900 dark:text-white">
              Batalkan Realisasi Ini?
            </h3>
            <p className="mt-1 text-xs text-neutral-500">
              Membatalkan realisasi akan membebaskan budget promo terkait. Masukkan alasan pembatalan (minimal 5 karakter).
            </p>
            <textarea
              value={voidReason}
              onChange={(e) => setVoidReason(e.target.value)}
              placeholder="Contoh: Koreksi nominal alokasi atau dokumen..."
              className="mt-3 w-full rounded-xl border border-neutral-200 p-3 text-xs dark:border-neutral-700 dark:bg-neutral-800 dark:text-white"
              rows={4}
            />
            <div className="mt-4 flex justify-end gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setVoidPromptOpen(false);
                  setVoidReason("");
                }}
                disabled={isSubmitting}
              >
                Batal
              </Button>
              <Button
                variant="default"
                size="sm"
                onClick={handleVoid}
                disabled={voidReason.trim().length < 5 || isSubmitting}
                className="bg-danger-600 hover:bg-danger-700"
              >
                Konfirmasi Pembatalan
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Edit Draft Modal */}
      <RealisasiCreateModal
        isOpen={isEditOpen}
        onClose={() => setIsEditOpen(false)}
        onSuccess={() => refetch()}
        initial={realisasi}
      />

      {/* Input / Edit ND Pembanding Modal */}
      <RealisasiNdModal
        isOpen={isNdModalOpen}
        onClose={() => setIsNdModalOpen(false)}
        onSuccess={() => {
          setActionSuccess("Data ND & pembanding berhasil diperbarui.");
          refetch();
        }}
        realisasi={realisasi}
      />
    </div>
  );
}
