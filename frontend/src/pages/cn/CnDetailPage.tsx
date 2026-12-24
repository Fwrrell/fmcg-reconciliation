import { useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  FileText,
  History,
  Info,
  Link2,
  RotateCcw,
  Send,
  Tag,
  XCircle,
} from "lucide-react";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ErrorState } from "@/components/common/ErrorState";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { Button } from "@/components/ui/button";
import {
  approveCreditNote,
  createCnKoreksi,
  getCreditNoteDetail,
  rejectCreditNote,
  submitCreditNote,
} from "@/services/cn";
import type {
  CnAlokasiItem,
  CnAliasItem,
  CnAuditItem,
  CnPemakaianItem,
} from "@/types/cn";
import { formatRupiah } from "@/lib/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { can } from "@/lib/permissions";
import { useRole } from "@/app/guards";
import { useAuthStore } from "@/store/useAuthStore";

const SELISIH_LABELS: Record<string, string> = {
  PEMBULATAN: "Pembulatan",
  LUAR_BIASA: "Dalam Toleransi",
  LEBIH: "Lebih Bayar",
  KURANG: "Kurang Bayar",
};

export default function CnDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const currentUser = useAuthStore((s) => s.user);
  const role = useRole();

  const [activeTab, setActiveTab] = useState<
    "alokasi" | "aliases" | "pemakaian" | "audit"
  >("alokasi");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const [isRejectOpen, setIsRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [rejectError, setRejectError] = useState<string | null>(null);

  const { data: cn, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["cn-detail", id],
    queryFn: () => getCreditNoteDetail(id || ""),
    enabled: Boolean(id),
  });

  const canWrite = can(role, "cn.write");
  const canApprove = can(role, "cn.approve") || Boolean(currentUser?.is_admin);
  const isMaker = Boolean(currentUser?.id && cn?.created_by === currentUser.id);
  const isTf = cn?.jenis === "TF";
  const docLabel = isTf ? "Pembayaran Transfer" : "Credit Note";
  const listPath = isTf ? "/pembayaran/tf" : "/pembayaran/cn";

  const handleSubmit = async (confirmOverClaim = false) => {
    if (!id) return;
    setActionError(null);
    setActionSuccess(null);
    setIsSubmitting(true);
    try {
      await submitCreditNote(id, confirmOverClaim ? { confirm_over_claim: true } : undefined);
      setActionSuccess(`${docLabel} berhasil diajukan untuk approval.`);
      refetch();
    } catch (err: any) {
      const code = err?.response?.data?.error?.code;
      const msg = getApiErrorMessage(err, `Gagal mengajukan ${docLabel}.`);
      if (code === "CLAIM_ALLOCATION_WARNING_CONFIRM_REQUIRED" && !confirmOverClaim) {
        if (window.confirm(`${msg}\n\nLanjutkan submit dengan konfirmasi?`)) {
          setIsSubmitting(false);
          void handleSubmit(true);
          return;
        }
      }
      setActionError(msg);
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
      await approveCreditNote(id);
      setActionSuccess(`${docLabel} berhasil disetujui (APPROVED).`);
      refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, `Gagal menyetujui ${docLabel}.`));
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
      await rejectCreditNote(id, trimmed);
      setIsRejectOpen(false);
      setRejectReason("");
      setActionSuccess(`${docLabel} telah ditolak.`);
      refetch();
    } catch (err) {
      setRejectError(getApiErrorMessage(err, `Gagal menolak ${docLabel}.`));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleKoreksi = async () => {
    if (!id || !cn) return;
    if (!window.confirm(`Buat koreksi untuk membalik nilai ${cn.no_cn}?`)) return;
    setActionError(null);
    setActionSuccess(null);
    setIsSubmitting(true);
    try {
      const kor = await createCnKoreksi(id);
      navigate(kor.jenis === "TF" ? `/cn/${kor.id}?jenis=TF` : `/cn/${kor.id}`);
    } catch (err) {
      setActionError(getApiErrorMessage(err, `Gagal membuat koreksi ${docLabel}.`));
    } finally {
      setIsSubmitting(false);
    }
  };

  const alokasiColumns = useMemo<DataTableColumn<CnAlokasiItem>[]>(
    () => [
      {
        key: "no_claim",
        header: "No Claim",
        primary: true,
        accessor: (r) => r.no_claim || "-",
        width: "180px",
        cell: (r) => (
          <div className="flex items-center gap-1.5">
            <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {r.no_claim || "-"}
            </span>
            {r.is_primary && (
              <span className="rounded bg-primary-50 px-1.5 py-0.5 text-[10px] font-semibold text-primary-700 dark:bg-primary-950/50 dark:text-primary-300">
                Utama
              </span>
            )}
          </div>
        ),
      },
      {
        key: "nominal",
        header: "Nominal Alokasi",
        accessor: (r) => r.nominal,
        align: "right",
        width: "160px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {formatRupiah(r.nominal)}
          </span>
        ),
      },
      {
        key: "claim_total",
        header: "Total Claim",
        accessor: (r) => r.claim_total ?? 0,
        align: "right",
        width: "160px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-600 dark:text-neutral-400">
            {r.claim_total != null ? formatRupiah(r.claim_total) : "-"}
          </span>
        ),
      },
      {
        key: "selisih",
        header: "Selisih",
        accessor: (r) => r.selisih ?? 0,
        align: "right",
        width: "150px",
        cell: (r) => (
          <span className="font-mono text-xs font-semibold text-neutral-800 dark:text-neutral-200">
            {r.selisih != null ? formatRupiah(r.selisih) : "-"}
          </span>
        ),
      },
      {
        key: "status_selisih",
        header: "Status Selisih",
        accessor: (r) => r.status_selisih || "-",
        width: "160px",
        cell: (r) => {
          const s = r.status_selisih;
          if (!s) return <span className="text-xs text-neutral-400">—</span>;
          let tone = "bg-neutral-100 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300";
          if (s === "PEMBULATAN" || s === "LUAR_BIASA") {
            tone = "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300";
          } else if (s === "LEBIH") {
            tone = "bg-amber-50 text-amber-700 dark:bg-amber-950/40 dark:text-amber-300";
          } else if (s === "KURANG") {
            tone = "bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300";
          }
          return (
            <span className={`inline-block rounded-md px-2 py-0.5 text-[11px] font-semibold ${tone}`}>
              {SELISIH_LABELS[s] ?? s}
            </span>
          );
        },
      },
    ],
    [],
  );

  const aliasColumns = useMemo<DataTableColumn<CnAliasItem>[]>(
    () => [
      {
        key: "source",
        header: "Sumber",
        primary: true,
        accessor: (r) => r.source,
        width: "180px",
        cell: (r) => (
          <span className="rounded bg-neutral-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
            {r.source}
          </span>
        ),
      },
      {
        key: "code",
        header: "Nomor Alias",
        accessor: (r) => r.code,
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {r.code}
          </span>
        ),
      },
      {
        key: "created_at",
        header: "Dicatat",
        accessor: (r) => r.created_at || "",
        width: "180px",
        cell: (r) => (
          <span className="text-xs text-neutral-500">
            {r.created_at ? new Date(r.created_at).toLocaleString("id-ID") : "-"}
          </span>
        ),
      },
    ],
    [],
  );

  type CnPemakaianRow = CnPemakaianItem & { id: string };

  const pemakaianColumns = useMemo<DataTableColumn<CnPemakaianRow>[]>(
    () => [
      {
        key: "no_usage",
        header: "No Pemakaian",
        primary: true,
        accessor: (r) => r.no_usage,
        width: "200px",
        cell: (r) => (
          <button
            type="button"
            onClick={() => navigate(`/cn-terpakai/${r.usage_id}`)}
            className="font-mono text-xs font-bold text-primary-600 hover:underline dark:text-primary-400"
          >
            {r.no_usage}
          </button>
        ),
      },
      {
        key: "tgl_bayar",
        header: "Tanggal Bayar",
        accessor: (r) => r.tgl_bayar || "-",
        width: "130px",
        cell: (r) => (
          <span className="text-xs text-neutral-600 dark:text-neutral-400">
            {r.tgl_bayar || "-"}
          </span>
        ),
      },
      {
        key: "nominal",
        header: "Nominal Dipakai",
        accessor: (r) => r.nominal,
        align: "right",
        width: "160px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {r.koreksi_dari_id ? `-${formatRupiah(r.nominal)}` : formatRupiah(r.nominal)}
          </span>
        ),
      },
      {
        key: "status",
        header: "Status",
        accessor: (r) => r.status,
        width: "130px",
        cell: (r) => <StatusBadge status={r.status} />,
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
        Memuat detail Credit Note...
      </div>
    );
  }

  if (isError || !cn) {
    return (
      <div className="space-y-4">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => navigate("/pembayaran/cn")}
          className="whitespace-nowrap"
        >
          <ArrowLeft className="mr-2 size-4" />
          Kembali ke Pembayaran CN
        </Button>
        <ErrorState
          message={
            error instanceof Error ? error.message : "Data pembayaran tidak dapat dimuat."
          }
          onRetry={() => refetch()}
        />
      </div>
    );
  }

  const canSubmit = canWrite && (cn.status === "DRAFT" || cn.status === "REJECTED");
  const canShowApproveReject = canApprove && cn.status === "SUBMITTED";
  const canKoreksi = canWrite && !cn.koreksi_dari_id;

  return (
    <div className="space-y-6">
      {/* Header Card */}
      <div className="rounded-xl border border-neutral-200 bg-white p-5 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => navigate(listPath)}
              className="size-9 p-0"
              title={isTf ? "Kembali ke Pembayaran TF" : "Kembali ke Pembayaran CN"}
            >
              <ArrowLeft className="size-5" />
            </Button>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-mono text-xl font-bold text-neutral-900 dark:text-white">
                  {cn.no_cn}
                </h1>
                <StatusBadge status={cn.status} />
                <span
                  className={`rounded px-2 py-0.5 text-xs font-semibold ${
                    cn.jenis === "TF"
                      ? "bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-300"
                      : "bg-neutral-100 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300"
                  }`}
                >
                  {cn.jenis}
                </span>
                <span className="rounded bg-neutral-100 px-2 py-0.5 text-xs font-semibold text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
                  {cn.sumber}
                </span>
                {cn.koreksi_dari_id && (
                  <button
                    type="button"
                    onClick={() =>
                      navigate(
                        isTf
                          ? `/cn/${cn.koreksi_dari_id}?jenis=TF`
                          : `/cn/${cn.koreksi_dari_id}`,
                      )
                    }
                    className="rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800 hover:underline dark:bg-amber-900/40 dark:text-amber-300"
                  >
                    {isTf ? "Koreksi dari Transfer asal" : "Koreksi dari CN asal"}
                  </button>
                )}
              </div>
              <p className="mt-1 text-xs text-neutral-500">
                {isTf ? "Tanggal Transfer" : "Tanggal CN"}: {cn.tgl_cn || "-"} • Total:{" "}
                <strong className="font-mono text-neutral-800 dark:text-neutral-200">
                  {formatRupiah(cn.total_cn)}
                </strong>
                {isTf && cn.transfer_account ? (
                  <>
                    {" "}• Rekening:{" "}
                    <span className="font-mono font-medium text-neutral-700 dark:text-neutral-300">
                      {cn.transfer_account}
                    </span>
                  </>
                ) : null}{" "}
                • Dibuat oleh {cn.created_by_name || "-"}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {canSubmit && (
              <Button
                onClick={() => void handleSubmit()}
                disabled={isSubmitting}
                className="flex items-center gap-2 whitespace-nowrap"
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

        {cn.status === "REJECTED" && cn.reject_reason && (
          <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300">
            <strong>Alasan Penolakan:</strong> {cn.reject_reason}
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

      {/* Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">
            {isTf ? "Total Transfer" : "Total CN"}
          </div>
          <div className="mt-1 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {formatRupiah(cn.total_cn)}
          </div>
          <div className="mt-1 flex items-center gap-2 text-xs text-neutral-500">
            <span>Status Pembayaran:</span>
            {cn.status_pembayaran ? (
              <StatusBadge status={cn.status_pembayaran} />
            ) : (
              <span>—</span>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">DPP</div>
          <div className="mt-1 font-mono text-xl font-bold text-neutral-900 dark:text-white">
            {cn.dpp != null ? formatRupiah(cn.dpp) : "—"}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            PPN Included: {cn.is_ppn_included ? "Ya" : "Tidak"}
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">PPN & PPh</div>
          <div className="mt-1 font-mono text-lg font-semibold text-neutral-800 dark:text-neutral-200">
            +{cn.ppn_amount != null ? formatRupiah(cn.ppn_amount) : "—"} / -
            {cn.pph_amount != null ? formatRupiah(cn.pph_amount) : "—"}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            Tarif: PPN {cn.ppn_rate ?? 0}% • PPh {cn.pph_rate ?? 0}%
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center justify-between text-xs text-neutral-500">
            <span>Total Net</span>
            <FileText className="size-4" />
          </div>
          <div className="mt-1 font-mono text-xl font-bold text-primary-600 dark:text-primary-400">
            {cn.total_net != null ? formatRupiah(cn.total_net) : "—"}
          </div>
          <div className="mt-1 text-xs text-neutral-500 truncate">
            {cn.catatan || "Tidak ada catatan"}
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="rounded-xl border border-neutral-200 bg-white p-5 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex border-b border-neutral-200 pb-3 dark:border-neutral-800">
          <div className="flex flex-wrap gap-2">
            <Button
              variant={activeTab === "alokasi" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("alokasi")}
              className="gap-2 text-xs"
            >
              <Link2 className="size-3.5" />
              <span>Alokasi Klaim ({cn.alokasi.length})</span>
            </Button>
            <Button
              variant={activeTab === "aliases" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("aliases")}
              className="gap-2 text-xs"
            >
              <Tag className="size-3.5" />
              <span>Nomor Lain ({cn.aliases.length})</span>
            </Button>
            <Button
              variant={activeTab === "pemakaian" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("pemakaian")}
              className="gap-2 text-xs"
            >
              <FileText className="size-3.5" />
              <span>Pemakaian ({cn.pemakaian?.length ?? 0})</span>
            </Button>
            <Button
              variant={activeTab === "audit" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("audit")}
              className="gap-2 text-xs"
            >
              <History className="size-3.5" />
              <span>Audit ({cn.audit.length})</span>
            </Button>
          </div>
        </div>

        <div className="mt-4">
          {activeTab === "alokasi" && (
            <DataTable
              rows={cn.alokasi}
              columns={alokasiColumns}
              selectable={false}
              searchable={false}
              pageSize={Infinity}
            />
          )}

          {activeTab === "aliases" &&
            (cn.aliases.length === 0 ? (
              <div className="py-8 text-center text-xs text-neutral-500">
                Belum ada nomor alias untuk {docLabel} ini.
              </div>
            ) : (
              <DataTable
                rows={cn.aliases}
                columns={aliasColumns}
                selectable={false}
                searchable={false}
                pageSize={Infinity}
              />
            ))}

          {activeTab === "pemakaian" &&
            ((cn.pemakaian?.length ?? 0) === 0 ? (
              <div className="py-8 text-center text-xs text-neutral-500">
                {docLabel} ini belum digunakan pada dokumen pemakaian.
              </div>
            ) : (
              <DataTable
                rows={(cn.pemakaian ?? []).map((p) => ({ ...p, id: p.usage_id }))}
                columns={pemakaianColumns}
                selectable={false}
                searchable={false}
                pageSize={Infinity}
              />
            ))}

          {activeTab === "audit" &&
            (cn.audit.length === 0 ? (
              <div className="py-8 text-center text-xs text-neutral-500">
                Belum ada catatan audit.
              </div>
            ) : (
              <DataTable
                rows={cn.audit}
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
              Tolak {docLabel}
            </h3>
            <p className="mt-1 text-xs text-neutral-500">
              Masukkan alasan penolakan minimal 10 karakter agar pembuat dapat memperbaiki data.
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
