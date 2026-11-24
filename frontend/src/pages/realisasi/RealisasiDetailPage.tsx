import { useState, useMemo } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  CheckCircle2,
  XCircle,
  Send,
  AlertCircle,
  Info,
  Building,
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
} from "@/services/realisasi";
import type { RealisasiBaris } from "@/types/finance";
import { formatRupiah } from "@/lib/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { getApiErrorMessage } from "@/lib/errors";
import { useRole } from "@/app/guards";

export default function RealisasiDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const currentUser = useAuthStore((s) => s.user);

  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [rejectPromptOpen, setRejectPromptOpen] = useState(false);
  const [rejectCatatan, setRejectCatatan] = useState("");

  const { data: realisasi, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["realisasi-detail", id],
    queryFn: () => getRealisasiDetail(id || ""),
    enabled: Boolean(id),
  });

  const isMaker = Boolean(currentUser?.id && realisasi?.created_by === currentUser.id);
  const role = useRole();
  const canApprove = Boolean(role === "ADMIN" || role === "APPROVER" || role === "SUPERADMIN" || currentUser?.is_admin);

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

  const columns = useMemo<DataTableColumn<RealisasiBaris>[]>(
    () => [
      {
        key: "no_dokumen",
        header: "No Kwitansi",
        primary: true,
        accessor: (r) => r.no_dokumen || "-",
        width: "160px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {r.no_dokumen || "-"}
          </span>
        ),
      },
      {
        key: "tgl_dokumen",
        header: "Tanggal",
        accessor: (r) => r.tgl_dokumen || "-",
        width: "110px",
        cell: (r) => <span className="text-xs text-neutral-600 dark:text-neutral-400">{r.tgl_dokumen || "-"}</span>,
      },
      {
        key: "outlet_name",
        header: "Outlet / Toko",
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
        key: "kategori",
        header: "Kategori",
        accessor: (r) => r.kategori || "-",
        width: "130px",
        cell: (r) => (
          <span className="rounded-md bg-neutral-100 px-2 py-0.5 text-[11px] font-medium text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
            {r.kategori || "UMUM"}
          </span>
        ),
      },
      {
        key: "nilai_realisasi",
        header: "Nilai Realisasi (Kwitansi)",
        accessor: (r) => r.nilai_realisasi,
        align: "right",
        width: "170px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {formatRupiah(r.nilai_realisasi)}
          </span>
        ),
      },
      {
        key: "nilai_pembanding",
        header: "Pembanding DPC/ND",
        accessor: (r) => r.nilai_pembanding || 0,
        align: "right",
        width: "160px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-600 dark:text-neutral-400">
            {r.nilai_pembanding ? formatRupiah(r.nilai_pembanding) : "-"}
          </span>
        ),
      },
      {
        key: "selisih",
        header: "Selisih Variance",
        accessor: (r) => r.selisih,
        align: "right",
        width: "140px",
        cell: (r) => {
          if (!r.nilai_pembanding) return <span className="text-xs text-neutral-400">-</span>;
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
              Periode {realisasi.periode_month} • {realisasi.nama_promo}
            </p>
          </div>
        </div>

        {/* Action Buttons for Maker-Checker */}
        <div className="flex items-center gap-2">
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
                  <span>Anda pembuat draf ini (Maker != Checker berlaku).</span>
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

      {/* Header Info Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Nilai Realisasi Bruto</div>
          <div className="mt-1 font-mono text-2xl font-bold text-neutral-900 dark:text-white">
            {formatRupiah(realisasi.total_bruto)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            D4 Rule: Nominal Kwitansi Resmi
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Total Pembanding DPC / ND</div>
          <div className="mt-1 font-mono text-2xl font-bold text-neutral-700 dark:text-neutral-300">
            {realisasi.total_pembanding > 0 ? formatRupiah(realisasi.total_pembanding) : "-"}
          </div>
          <div className="mt-1 text-xs text-neutral-500">Nilai dokumen laporan distributor</div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Selisih Variance Pembanding</div>
          <div
            className={`mt-1 font-mono text-2xl font-bold ${
              realisasi.selisih === 0
                ? "text-success-600 dark:text-success-400"
                : "text-amber-600 dark:text-amber-400"
            }`}
          >
            {formatRupiah(realisasi.selisih)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {realisasi.selisih === 0 ? "Seimbang 100%" : "Perlu verifikasi klaim"}
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Maker & Checker</div>
          <div className="mt-1 text-sm font-semibold text-neutral-900 dark:text-white">
            Pembuat: {realisasi.created_by_name || "Sistem"}
          </div>
          <div className="text-xs text-neutral-500">
            Penyetuju: {realisasi.approved_by_name || "Belum disetujui"}
          </div>
        </div>
      </div>

      {/* Kwitansi Baris Table */}
      <div className="rounded-xl border border-neutral-200 bg-white p-5 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-neutral-900 dark:text-white">
              Daftar Baris Kwitansi Terhubung ({realisasi.baris?.length || 0})
            </h2>
            <p className="text-xs text-neutral-500">
              Setiap baris merupakan kwitansi fisik/digital yang telah divalidasi dan dikunci dalam realisasi ini.
            </p>
          </div>
        </div>

        <DataTable
          rows={realisasi.baris || []}
          columns={columns}
          selectable={false}
          searchable={false}
          pageSize={Infinity}
        />
      </div>

      {/* Reject Modal */}
      {rejectPromptOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-neutral-200 bg-white p-6 shadow-2xl dark:border-neutral-800 dark:bg-neutral-900">
            <h3 className="text-base font-bold text-neutral-900 dark:text-white">
              Tolak Realisasi Ini?
            </h3>
            <p className="mt-1 text-xs text-neutral-500">
              Masukkan alasan penolakan agar pembuat (maker) dapat memperbaiki dokumen atau nominal.
            </p>
            <textarea
              value={rejectCatatan}
              onChange={(e) => setRejectCatatan(e.target.value)}
              placeholder="Contoh: Nominal kwitansi Toko Rejeki 2 tidak sesuai bukti fisik..."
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
    </div>
  );
}
