import { useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  CheckCheck,
  CheckCircle2,
  CreditCard,
  FileText,
  History,
  Info,
  Link2,
  RotateCcw,
  Send,
  Sparkles,
  XCircle,
} from "lucide-react";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ErrorState } from "@/components/common/ErrorState";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { Button } from "@/components/ui/button";
import {
  approveCnUsage,
  confirmCnUsageLink,
  createCnUsageKoreksi,
  getCnUsageDetail,
  rejectCnUsage,
  submitCnUsage,
  suggestCnUsageLinks,
} from "@/services/cn";
import type {
  CnAuditItem,
  CnUsageCnItem,
  CnUsageDo,
  CnUsageLink,
} from "@/types/cn";
import { formatRupiah } from "@/lib/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { can } from "@/lib/permissions";
import { useRole } from "@/app/guards";
import { useAuthStore } from "@/store/useAuthStore";

export default function CnUsageDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const currentUser = useAuthStore((s) => s.user);
  const role = useRole();

  const [activeTab, setActiveTab] = useState<
    "baris" | "cn" | "usulan" | "audit"
  >("baris");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [suggestedLinks, setSuggestedLinks] = useState<CnUsageLink[] | null>(
    null,
  );
  const [loadingUsulan, setLoadingUsulan] = useState(false);

  const [isRejectOpen, setIsRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [rejectError, setRejectError] = useState<string | null>(null);

  const {
    data: usage,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["cn-usage-detail", id],
    queryFn: () => getCnUsageDetail(id || ""),
    enabled: Boolean(id),
  });

  const canUsage = can(role, "cn.usage");
  const canApprove = can(role, "cn.approve") || Boolean(currentUser?.is_admin);
  const isMaker = Boolean(
    currentUser?.id && usage?.created_by === currentUser.id,
  );

  const allLinks = useMemo<CnUsageLink[]>(() => {
    if (suggestedLinks !== null) return suggestedLinks;
    if (!usage) return [];
    const list: CnUsageLink[] = [];
    for (const row of usage.baris) {
      for (const lk of row.links) {
        list.push({
          ...lk,
          cn_usage_do_id: row.id,
          no_do: row.no_do,
          nilai_do: row.nilai,
        });
      }
    }
    return list;
  }, [usage, suggestedLinks]);

  const handleSubmit = async () => {
    if (!id) return;
    setActionError(null);
    setActionSuccess(null);
    setIsSubmitting(true);
    try {
      await submitCnUsage(id);
      setActionSuccess("Dokumen pemakaian CN berhasil diajukan.");
      await refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal mengajukan dokumen."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleApprove = async () => {
    if (!id) return;
    setActionError(null);
    setActionSuccess(null);
    setIsSubmitting(true);
    try {
      await approveCnUsage(id);
      setActionSuccess("Dokumen pemakaian CN berhasil disetujui (APPROVED).");
      await refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menyetujui dokumen."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleConfirmReject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id) return;
    const trimmed = rejectReason.trim();
    if (trimmed.length < 10) {
      setRejectError("Alasan penolakan wajib diisi minimal 10 karakter.");
      return;
    }

    setRejectError(null);
    setActionError(null);
    setActionSuccess(null);
    setIsSubmitting(true);
    try {
      await rejectCnUsage(id, trimmed);
      setIsRejectOpen(false);
      setRejectReason("");
      setActionSuccess("Dokumen pemakaian CN telah ditolak.");
      await refetch();
    } catch (err) {
      setRejectError(getApiErrorMessage(err, "Gagal menolak dokumen."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleKoreksi = async () => {
    if (!id || !usage) return;
    if (
      !window.confirm(
        `Buat dokumen koreksi untuk membalik nilai ${usage.no_usage}?`,
      )
    ) {
      return;
    }
    setActionError(null);
    setActionSuccess(null);
    setIsSubmitting(true);
    try {
      const kor = await createCnUsageKoreksi(id);
      navigate(`/cn-terpakai/${kor.id}`);
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal membuat dokumen koreksi."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleLoadUsulan = async () => {
    if (!id) return;
    setActionError(null);
    setLoadingUsulan(true);
    try {
      const links = await suggestCnUsageLinks(id);
      setSuggestedLinks(links);
      await refetch();
    } catch (err) {
      setActionError(
        getApiErrorMessage(err, "Gagal membuat usulan pasangan CN-DO."),
      );
    } finally {
      setLoadingUsulan(false);
    }
  };

  const handleToggleLink = async (link: CnUsageLink) => {
    if (!id) return;
    setActionError(null);
    setIsSubmitting(true);
    const nextStatus =
      link.status === "DIKONFIRMASI" ? "SARAN" : "DIKONFIRMASI";
    try {
      const updated = await confirmCnUsageLink(id, link.id, {
        status: nextStatus,
      });
      setSuggestedLinks((prev) =>
        prev
          ? prev.map((item) =>
              item.id === updated.id ? { ...item, ...updated } : item,
            )
          : null,
      );
      await refetch();
    } catch (err) {
      setActionError(
        getApiErrorMessage(err, "Gagal memperbarui status pasangan CN-DO."),
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleBulkConfirm = async () => {
    if (!id) return;
    const pending = allLinks.filter((lk) => lk.status === "SARAN");
    if (pending.length === 0) return;
    setActionError(null);
    setActionSuccess(null);
    setIsSubmitting(true);
    try {
      for (const lk of pending) {
        await confirmCnUsageLink(id, lk.id, { status: "DIKONFIRMASI" });
      }
      setActionSuccess(
        `${pending.length} usulan pasangan CN-DO berhasil dikonfirmasi.`,
      );
      setSuggestedLinks(null);
      await refetch();
    } catch (err) {
      setActionError(
        getApiErrorMessage(err, "Gagal mengonfirmasi semua usulan."),
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const barisColumns = useMemo<DataTableColumn<CnUsageDo>[]>(
    () => [
      {
        key: "no_do",
        header: "No DO / Dokumen",
        primary: true,
        accessor: (r) => r.no_do,
        width: "190px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {r.no_do}
          </span>
        ),
      },
      {
        key: "jenis_dokumen",
        header: "Jenis",
        accessor: (r) => r.jenis_dokumen || "-",
        width: "140px",
        cell: (r) => (
          <span className="rounded bg-neutral-100 px-2 py-0.5 text-[11px] font-semibold text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
            {r.jenis_dokumen || "-"}
          </span>
        ),
      },
      {
        key: "tgl_dokumen",
        header: "Tgl Dokumen",
        accessor: (r) => r.tgl_dokumen || "-",
        width: "130px",
        cell: (r) => (
          <span className="text-xs text-neutral-600 dark:text-neutral-400">
            {r.tgl_dokumen || "-"}
          </span>
        ),
      },
      {
        key: "nilai",
        header: "Nilai",
        accessor: (r) => r.nilai,
        align: "right",
        width: "160px",
        cell: (r) => (
          <span
            className={`font-mono text-xs font-bold ${
              r.nilai < 0
                ? "text-red-600 dark:text-red-400"
                : "text-neutral-900 dark:text-neutral-100"
            }`}
          >
            {formatRupiah(r.nilai)}
          </span>
        ),
      },
      {
        key: "keterangan",
        header: "Keterangan",
        accessor: (r) => r.keterangan || "",
        cell: (r) => (
          <span className="text-xs text-neutral-600 dark:text-neutral-400">
            {r.keterangan || "—"}
          </span>
        ),
      },
    ],
    [],
  );

  type CnUsageCnRow = CnUsageCnItem & { id: string };

  const cnColumns = useMemo<DataTableColumn<CnUsageCnRow>[]>(
    () => [
      {
        key: "no_cn",
        header: "No CN",
        primary: true,
        accessor: (r) => r.no_cn || "-",
        width: "190px",
        cell: (r) => (
          <button
            type="button"
            onClick={() => navigate(`/cn/${r.credit_note_id}`)}
            className="font-mono text-xs font-bold text-primary-600 hover:underline dark:text-primary-400"
          >
            {r.no_cn || "-"}
          </button>
        ),
      },
      {
        key: "tgl_cn",
        header: "Tanggal CN",
        accessor: (r) => r.tgl_cn || "-",
        width: "120px",
        cell: (r) => (
          <span className="text-xs text-neutral-600 dark:text-neutral-400">
            {r.tgl_cn || "-"}
          </span>
        ),
      },
      {
        key: "total_cn",
        header: "Total CN",
        accessor: (r) => r.total_cn,
        align: "right",
        width: "150px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {formatRupiah(r.total_cn)}
          </span>
        ),
      },
      {
        key: "nominal",
        header: "Dipakai di Dokumen Ini",
        accessor: (r) => r.nominal,
        align: "right",
        width: "170px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {formatRupiah(r.nominal)}
          </span>
        ),
      },
      {
        key: "sisa",
        header: "Sisa CN",
        accessor: (r) => r.sisa,
        align: "right",
        width: "150px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {formatRupiah(r.sisa)}
          </span>
        ),
      },
      {
        key: "status_pembayaran",
        header: "Status Pembayaran",
        accessor: (r) => r.status_pembayaran || "-",
        width: "160px",
        cell: (r) =>
          r.status_pembayaran ? (
            <StatusBadge status={r.status_pembayaran} />
          ) : (
            <span className="text-xs text-neutral-400">—</span>
          ),
      },
    ],
    [navigate],
  );

  const auditColumns = useMemo<DataTableColumn<CnAuditItem>[]>(
    () => [
      {
        key: "ts",
        header: "Waktu",
        primary: true,
        accessor: (r) => r.ts || "",
        width: "170px",
        cell: (r) => (
          <span className="text-xs text-neutral-600 dark:text-neutral-400">
            {r.ts ? new Date(r.ts).toLocaleString("id-ID") : "-"}
          </span>
        ),
      },
      {
        key: "action",
        header: "Aksi",
        accessor: (r) => r.action,
        width: "160px",
        cell: (r) => (
          <span className="rounded bg-neutral-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-neutral-800 dark:bg-neutral-800 dark:text-neutral-200">
            {r.action}
          </span>
        ),
      },
      {
        key: "actor",
        header: "Pengguna",
        accessor: (r) => r.actor || "-",
        width: "160px",
        cell: (r) => (
          <span className="text-xs text-neutral-800 dark:text-neutral-200">
            {r.actor || "-"}
          </span>
        ),
      },
      {
        key: "detail",
        header: "Detail",
        accessor: (r) => (r.detail ? JSON.stringify(r.detail) : ""),
        cell: (r) => (
          <span className="font-mono text-[11px] text-neutral-500">
            {r.detail ? JSON.stringify(r.detail) : "-"}
          </span>
        ),
      },
    ],
    [],
  );

  if (isLoading) {
    return (
      <div className="flex h-64 items-center justify-center text-xs text-neutral-500">
        Memuat detail pemakaian CN...
      </div>
    );
  }

  if (isError || !usage) {
    return (
      <div className="space-y-4">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => navigate("/cn-terpakai")}
        >
          <ArrowLeft className="mr-2 size-4" />
          Kembali ke Daftar CN Terpakai
        </Button>
        <ErrorState
          message={
            error instanceof Error
              ? error.message
              : "Dokumen pemakaian CN tidak dapat dimuat."
          }
          onRetry={() => refetch()}
        />
      </div>
    );
  }

  const canSubmit =
    canUsage && (usage.status === "DRAFT" || usage.status === "REJECTED");
  const canShowApproveReject = canApprove && usage.status === "SUBMITTED";
  const canKoreksi = canUsage && !usage.koreksi_dari_id;
  const pendingSuggestionsCount = allLinks.filter(
    (lk) => lk.status === "SARAN",
  ).length;

  return (
    <div className="space-y-6">
      {/* Header Card */}
      <div className="rounded-xl border border-neutral-200 bg-white p-5 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => navigate("/cn-terpakai")}
              className="size-9 p-0"
            >
              <ArrowLeft className="size-5" />
            </Button>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-mono text-xl font-bold text-neutral-900 dark:text-white">
                  {usage.no_usage}
                </h1>
                <StatusBadge status={usage.status} />
                <span className="rounded bg-neutral-100 px-2 py-0.5 text-xs font-semibold text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
                  {usage.sumber} • {usage.sign_convention}
                </span>
                {usage.koreksi_dari_id && (
                  <button
                    type="button"
                    onClick={() =>
                      navigate(`/cn-terpakai/${usage.koreksi_dari_id}`)
                    }
                    className="rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800 hover:underline dark:bg-amber-900/40 dark:text-amber-300"
                  >
                    Koreksi dari dokumen asal
                  </button>
                )}
              </div>
              <p className="mt-1 text-xs text-neutral-500">
                Tanggal Bayar: {usage.tgl_bayar || "-"} • Unit:{" "}
                {usage.unit || "-"} • Dibuat oleh{" "}
                {usage.created_by_name || "-"}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {canSubmit && (
              <Button
                onClick={handleSubmit}
                disabled={isSubmitting}
                className="flex items-center gap-2 shadow-xs"
              >
                <Send className="size-4" />
                <span>Submit</span>
              </Button>
            )}

            {canShowApproveReject && (
              <>
                {isMaker && (
                  <div className="flex items-center gap-1.5 rounded-lg bg-amber-50 px-3 py-1.5 text-xs text-amber-700 dark:bg-amber-950/30 dark:text-amber-300">
                    <Info className="size-4 shrink-0" />
                    <span>Anda pembuat dokumen ini (tidak dapat approve milik sendiri).</span>
                  </div>
                )}
                <Button
                  variant="outline"
                  onClick={() => {
                    setRejectReason("");
                    setRejectError(null);
                    setIsRejectOpen(true);
                  }}
                  disabled={isSubmitting}
                  className="flex items-center gap-2 border-red-200 text-red-700 hover:bg-red-50"
                >
                  <XCircle className="size-4" />
                  <span>Tolak</span>
                </Button>
                <Button
                  onClick={handleApprove}
                  disabled={isSubmitting || isMaker}
                  className="flex items-center gap-2 bg-emerald-600 text-white hover:bg-emerald-700"
                >
                  <CheckCircle2 className="size-4" />
                  <span>Approve</span>
                </Button>
              </>
            )}

            {canKoreksi && (
              <Button
                variant="outline"
                onClick={handleKoreksi}
                disabled={isSubmitting}
                className="flex items-center gap-2"
              >
                <RotateCcw className="size-4" />
                <span>Koreksi</span>
              </Button>
            )}
          </div>
        </div>

        {usage.status === "REJECTED" && usage.reject_reason && (
          <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300">
            <strong>Alasan Penolakan:</strong> {usage.reject_reason}
          </div>
        )}
      </div>

      {actionError && (
        <div className="flex items-center gap-2 rounded-xl bg-red-50 p-3 text-xs text-red-700 dark:bg-red-950/30 dark:text-red-300">
          <AlertCircle className="size-4 shrink-0" />
          <span>{actionError}</span>
        </div>
      )}

      {actionSuccess && (
        <div className="flex items-center gap-2 rounded-xl bg-emerald-50 p-3 text-xs text-emerald-700 dark:bg-emerald-950/30 dark:text-emerald-300">
          <CheckCircle2 className="size-4 shrink-0" />
          <span>{actionSuccess}</span>
        </div>
      )}

      {/* Always show Σ DO vs Σ CN and residual */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Total Dokumen</div>
          <div
            className={`mt-1 font-mono text-xl font-bold ${
              usage.total < 0
                ? "text-red-600 dark:text-red-400"
                : "text-neutral-900 dark:text-white"
            }`}
          >
            {formatRupiah(usage.total)}
          </div>
          <div className="mt-1 text-xs text-neutral-500 truncate">
            {usage.catatan || "Tidak ada catatan"}
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Σ Baris DO (Absolut)</div>
          <div className="mt-1 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {formatRupiah(usage.sum_do)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {usage.baris.length} baris dokumen
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Σ CN Dipakai</div>
          <div className="mt-1 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {formatRupiah(usage.sum_cn)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {usage.cn_dipakai.length} Credit Note
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Selisih (Σ DO − Σ CN)</div>
          <div
            className={`mt-1 font-mono text-xl font-bold ${
              Math.abs(usage.selisih) <= 1
                ? "text-emerald-600 dark:text-emerald-400"
                : "text-amber-600 dark:text-amber-400"
            }`}
          >
            {formatRupiah(usage.selisih)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {Math.abs(usage.selisih) <= 1 ? "Seimbang" : "Belum seimbang"}
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="rounded-xl border border-neutral-200 bg-white p-5 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex border-b border-neutral-200 pb-3 dark:border-neutral-800">
          <div className="flex flex-wrap gap-2">
            <Button
              variant={activeTab === "baris" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("baris")}
              className="gap-2 text-xs"
            >
              <FileText className="size-3.5" />
              <span>Baris DO ({usage.baris.length})</span>
            </Button>
            <Button
              variant={activeTab === "cn" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("cn")}
              className="gap-2 text-xs"
            >
              <CreditCard className="size-3.5" />
              <span>CN Dipakai ({usage.cn_dipakai.length})</span>
            </Button>
            <Button
              variant={activeTab === "usulan" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("usulan")}
              className="gap-2 text-xs"
            >
              <Link2 className="size-3.5" />
              <span>Usulan Pasangan ({allLinks.length})</span>
            </Button>
            <Button
              variant={activeTab === "audit" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("audit")}
              className="gap-2 text-xs"
            >
              <History className="size-3.5" />
              <span>Audit ({usage.audit.length})</span>
            </Button>
          </div>
        </div>

        <div className="mt-4">
          {activeTab === "baris" && (
            <DataTable
              rows={usage.baris}
              columns={barisColumns}
              selectable={false}
              searchable={false}
              pageSize={Infinity}
            />
          )}

          {activeTab === "cn" &&
            (usage.cn_dipakai.length === 0 ? (
              <div className="py-8 text-center text-xs text-neutral-500">
                Belum ada Credit Note terdaftar yang ditautkan ke dokumen ini.
              </div>
            ) : (
              <DataTable
                rows={usage.cn_dipakai.map((c) => ({
                  ...c,
                  id: c.credit_note_id,
                }))}
                columns={cnColumns}
                selectable={false}
                searchable={false}
                pageSize={Infinity}
              />
            ))}

          {activeTab === "usulan" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-neutral-500">
                  Pasangan CN↔DO dibuat sebagai usulan sistem sampai Anda
                  mengonfirmasinya. Konfirmasi tidak mengubah nominal pada CN Dipakai.
                </p>
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={handleLoadUsulan}
                    disabled={loadingUsulan}
                    className="gap-1.5 text-xs"
                  >
                    <Sparkles className="size-3.5" />
                    <span>
                      {loadingUsulan ? "Mencari..." : "Buat Usulan Pasangan"}
                    </span>
                  </Button>
                  {canUsage && pendingSuggestionsCount > 0 && (
                    <Button
                      type="button"
                      size="sm"
                      onClick={handleBulkConfirm}
                      disabled={isSubmitting}
                      className="gap-1.5 text-xs"
                    >
                      <CheckCheck className="size-3.5" />
                      <span>
                        Konfirmasi Semua ({pendingSuggestionsCount})
                      </span>
                    </Button>
                  )}
                </div>
              </div>

              {allLinks.length === 0 ? (
                <div className="rounded-lg border border-dashed border-neutral-200 py-8 text-center text-xs text-neutral-500 dark:border-neutral-800">
                  Belum ada pasangan CN↔DO. Klik{" "}
                  <strong>Buat Usulan Pasangan</strong> untuk menghasilkan saran.
                </div>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-neutral-200 dark:border-neutral-800">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-neutral-200 bg-neutral-50 text-neutral-600 dark:border-neutral-800 dark:bg-neutral-800/60 dark:text-neutral-300">
                      <tr>
                        <th className="px-3 py-2.5">No DO</th>
                        <th className="px-3 py-2.5">No CN</th>
                        <th className="px-3 py-2.5 text-right">Nominal</th>
                        <th className="px-3 py-2.5 text-center">Skor</th>
                        <th className="px-3 py-2.5">Status Pasangan</th>
                        {canUsage && (
                          <th className="px-3 py-2.5 text-right">Aksi</th>
                        )}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-neutral-100 dark:divide-neutral-800">
                      {allLinks.map((lk) => {
                        const isConfirmed = lk.status === "DIKONFIRMASI";
                        return (
                          <tr key={lk.id}>
                            <td className="px-3 py-2.5 font-mono font-semibold text-neutral-900 dark:text-neutral-100">
                              {lk.no_do || "-"}
                            </td>
                            <td className="px-3 py-2.5 font-mono font-semibold text-neutral-800 dark:text-neutral-200">
                              {lk.no_cn || "-"}
                            </td>
                            <td className="px-3 py-2.5 text-right font-mono font-bold text-neutral-900 dark:text-neutral-100">
                              {formatRupiah(lk.nominal)}
                            </td>
                            <td className="px-3 py-2.5 text-center font-mono text-neutral-600 dark:text-neutral-400">
                              {lk.match_score != null ? `${lk.match_score}%` : "—"}
                            </td>
                            <td className="px-3 py-2.5">
                              <span
                                className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                                  isConfirmed
                                    ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-400"
                                    : "bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-400"
                                }`}
                              >
                                {isConfirmed
                                  ? "dikonfirmasi"
                                  : "usulan sistem — belum dikonfirmasi"}
                              </span>
                            </td>
                            {canUsage && (
                              <td className="px-3 py-2.5 text-right">
                                <Button
                                  type="button"
                                  variant={isConfirmed ? "outline" : "default"}
                                  size="sm"
                                  disabled={isSubmitting}
                                  onClick={() => handleToggleLink(lk)}
                                  className="h-7 px-2.5 text-[11px]"
                                >
                                  {isConfirmed
                                    ? "Kembalikan ke Usulan"
                                    : "Konfirmasi"}
                                </Button>
                              </td>
                            )}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {activeTab === "audit" &&
            (usage.audit.length === 0 ? (
              <div className="py-8 text-center text-xs text-neutral-500">
                Belum ada catatan audit.
              </div>
            ) : (
              <DataTable
                rows={usage.audit}
                columns={auditColumns}
                selectable={false}
                searchable={false}
                pageSize={Infinity}
              />
            ))}
        </div>
      </div>

      {/* Reject Reason Modal */}
      {isRejectOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-neutral-200 bg-white p-6 shadow-2xl dark:border-neutral-800 dark:bg-neutral-900">
            <h3 className="text-base font-bold text-neutral-900 dark:text-white">
              Tolak Dokumen Pemakaian CN
            </h3>
            <p className="mt-1 text-xs text-neutral-500">
              Masukkan alasan penolakan minimal 10 karakter agar pembuat dapat
              memperbaiki data.
            </p>

            {rejectError && (
              <div className="mt-3 flex items-center gap-2 rounded-lg bg-red-50 p-2.5 text-xs text-red-700 dark:bg-red-950/30 dark:text-red-300">
                <AlertCircle className="size-4 shrink-0" />
                <span>{rejectError}</span>
              </div>
            )}

            <form onSubmit={handleConfirmReject} className="mt-4 space-y-3">
              <div>
                <textarea
                  value={rejectReason}
                  onChange={(e) => setRejectReason(e.target.value)}
                  placeholder="Minimal 10 karakter..."
                  className="w-full rounded-xl border border-neutral-200 p-2.5 text-xs dark:border-neutral-700 dark:bg-neutral-800 dark:text-white"
                  rows={3}
                  required
                />
                <div className="mt-1 text-right text-[11px] text-neutral-400">
                  {rejectReason.trim().length}/10 karakter minimum
                </div>
              </div>

              <div className="flex justify-end gap-2 border-t border-neutral-100 pt-3 dark:border-neutral-800">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setIsRejectOpen(false)}
                  disabled={isSubmitting}
                >
                  Batal
                </Button>
                <Button
                  type="submit"
                  size="sm"
                  disabled={isSubmitting || rejectReason.trim().length < 10}
                  className="bg-red-600 text-white hover:bg-red-700"
                >
                  Konfirmasi Tolak
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
