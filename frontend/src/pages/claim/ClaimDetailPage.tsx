import { useState, useMemo } from "react";
import { Link, useParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  CheckCircle2,
  XCircle,
  Send,
  AlertCircle,
  Calculator,
  Building,
  Sparkles,
  Link2,
  Trash2,
  Edit3,
  FileSpreadsheet,
  Info,
  ExternalLink,
} from "lucide-react";
import { StatusBadge, statusLabel } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { ErrorState } from "@/components/common/ErrorState";
import {
  getClaimDetail,
  submitClaim,
  approveClaim,
  rejectClaim,
  updatePrincipalStatus,
  removeAlokasi,
} from "@/services/claim";
import type {
  ClaimProgram,
  ClaimBaris,
  ClaimAlokasi,
  PrincipalStatus,
} from "@/types/finance";
import { PPN_TYPE_LABEL, formatRupiah } from "@/lib/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { getApiErrorMessage } from "@/lib/errors";
import { useRole } from "@/app/guards";
import { ClaimAlokasiModal } from "./ClaimAlokasiModal";

export default function ClaimDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const currentUser = useAuthStore((s) => s.user);

  const [activeTab, setActiveTab] = useState<"program" | "alokasi" | "baris">("program");
  const [isAlokasiOpen, setIsAlokasiOpen] = useState(false);
  const [isPrincipalModalOpen, setIsPrincipalModalOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  // Principal modal form state
  const [pStatus, setPStatus] = useState<PrincipalStatus>("DISETUJUI");
  const [pApprovedAmount, setPApprovedAmount] = useState<string>("");
  const [pTglSetuju, setPTglSetuju] = useState(new Date().toISOString().slice(0, 10));
  const [pCatatan, setPCatatan] = useState("");

  const { data: claim, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["claim-detail", id],
    queryFn: () => getClaimDetail(id || ""),
    enabled: Boolean(id),
  });

  const isMaker = Boolean(currentUser?.id && claim?.created_by === currentUser.id);
  const role = useRole();
  const canApprove = Boolean(role === "ADMIN" || role === "APPROVER" || role === "SUPERADMIN" || currentUser?.is_admin);

  const handleSubmit = async () => {
    if (!id) return;
    setActionError(null);
    setIsSubmitting(true);
    try {
      await submitClaim(id);
      setActionSuccess("Klaim berhasil diajukan untuk approval internal (SUBMITTED).");
      refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal mengajukan klaim."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleApprove = async () => {
    if (!id) return;
    setActionError(null);
    setIsSubmitting(true);
    try {
      await approveClaim(id);
      setActionSuccess("Klaim berhasil disetujui (APPROVED).");
      refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menyetujui klaim."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleReject = async () => {
    const reason = window.prompt("Masukkan alasan penolakan klaim:");
    if (!id || !reason?.trim()) return;
    setActionError(null);
    setIsSubmitting(true);
    try {
      await rejectClaim(id, reason.trim());
      setActionSuccess("Klaim telah ditolak.");
      refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menolak klaim."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleSavePrincipalStatus = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id) return;
    const parsedApproved = pApprovedAmount.trim() !== "" ? Number(pApprovedAmount) : NaN;
    if (!Number.isFinite(parsedApproved) || parsedApproved < 0) {
      setActionError("Nominal disetujui principal tidak valid atau bernilai negatif.");
      return;
    }
    setActionError(null);
    setIsSubmitting(true);
    try {
      await updatePrincipalStatus(id, {
        status_principal: pStatus,
        amount_approved_principal: Math.round((parsedApproved + Number.EPSILON) * 100) / 100,
        tgl_persetujuan_principal: pTglSetuju,
        catatan_principal: pCatatan.trim() || undefined,
      });
      setActionSuccess("Status prinsipal berhasil diperbarui.");
      setIsPrincipalModalOpen(false);
      refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal update status prinsipal."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRemoveAlokasi = async (alokasiId: string) => {
    if (!id || !window.confirm("Hapus penautan alokasi ini?")) return;
    setActionError(null);
    try {
      await removeAlokasi(id, alokasiId);
      setActionSuccess("Alokasi berhasil dihapus.");
      refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menghapus alokasi."));
    }
  };

  // Columns for Program table
  const programColumns = useMemo<DataTableColumn<ClaimProgram>[]>(
    () => [
      {
        key: "kode_promo",
        header: "Kode Promo",
        primary: true,
        accessor: (r) => r.kode_promo || "-",
        width: "160px",
        cell: (r) => (
          <div className="flex items-center gap-1.5">
            <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {r.kode_promo || "-"}
            </span>
            {r.is_primary && (
              <span className="rounded-md bg-primary-50 px-1.5 py-0.5 text-[10px] font-semibold text-primary-700 dark:bg-primary-950/50 dark:text-primary-300">
                Utama
              </span>
            )}
          </div>
        ),
      },
      {
        key: "nama_promo",
        header: "Nama Promo",
        accessor: (r) => r.nama_promo || "-",
        cell: (r) => <span className="text-xs text-neutral-700 dark:text-neutral-300">{r.nama_promo || "-"}</span>,
      },
      {
        key: "ppn_type",
        header: "Pajak Program",
        accessor: (r) => r.ppn_type || "-",
        width: "160px",
        cell: (r) => (
          <div className="text-xs">
            <div className="font-medium text-neutral-800 dark:text-neutral-200">
              {r.ppn_type ? PPN_TYPE_LABEL[r.ppn_type] || r.ppn_type : "-"}
            </div>
            <div className="text-[11px] text-neutral-500">
              PPN {r.ppn_type === "TANPA_PPN" ? 0 : (r.ppn_rate ?? 0)}% | PPh {r.pph_rate ?? 0}%
            </div>
          </div>
        ),
      },
      {
        key: "dpp",
        header: "DPP",
        accessor: (r) => r.dpp ?? r.nominal,
        align: "right",
        width: "145px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-800 dark:text-neutral-200">
            {formatRupiah(r.dpp ?? r.nominal)}
          </span>
        ),
      },
      {
        key: "ppn_amount",
        header: "PPN Claim",
        accessor: (r) => r.ppn_amount ?? 0,
        align: "right",
        width: "130px",
        cell: (r) => (
          <div className="text-right font-mono text-xs text-neutral-700 dark:text-neutral-300">
            <div>{formatRupiah(r.ppn_amount ?? 0)}</div>
            {r.ppn_type === "PPN_DIRECT" && (
              <div className="text-[10px] text-amber-600 dark:text-amber-400">
                PPN Direct (Rp 0)
              </div>
            )}
            {r.ppn_type === "TANPA_PPN" && (
              <div className="text-[10px] text-neutral-500">
                Tanpa PPN (Rp 0)
              </div>
            )}
          </div>
        ),
      },
      {
        key: "pph_amount",
        header: "PPh",
        accessor: (r) => r.pph_amount ?? 0,
        align: "right",
        width: "125px",
        cell: (r) => (
          <span className="font-mono text-xs text-danger-600">
            -{formatRupiah(r.pph_amount ?? 0)}
          </span>
        ),
      },
      {
        key: "nominal",
        header: "Subtotal Claim",
        accessor: (r) => r.nominal,
        align: "right",
        width: "160px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
            {formatRupiah(r.nominal)}
          </span>
        ),
      },
    ],
    []
  );

  // Columns for Alokasi table
  const alokasiColumns = useMemo<DataTableColumn<ClaimAlokasi>[]>(
    () => [
      {
        key: "no_invoice",
        header: "No Invoice / Dokumen",
        primary: true,
        multiline: true,
        accessor: (r) => r.no_invoice || r.no_dokumen || "-",
        width: "220px",
        cell: (r) => (
          <div className="space-y-0.5">
            <span className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {r.no_invoice || r.no_dokumen || "-"}
            </span>
            {r.target_type === "PROMO_ENTRI" && (
              <div>
                <Link
                  to={r.promo_entri_id ? `/promo/entri/${r.promo_entri_id}` : "#"}
                  className="inline-flex items-center rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700 hover:underline dark:bg-emerald-950/40 dark:text-emerald-300"
                >
                  Langsung Entri{r.kode_promo ? ` · ${r.kode_promo}` : ""}
                </Link>
              </div>
            )}
          </div>
        ),
      },
      {
        key: "outlet_name",
        header: "Nama Outlet",
        accessor: (r) => r.outlet_name || "-",
        cell: (r) => <span className="text-xs text-neutral-700 dark:text-neutral-300">{r.outlet_name || "-"}</span>,
      },
      {
        key: "nominal",
        header: "Nominal",
        accessor: (r) => r.nominal,
        align: "right",
        width: "170px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-primary-600 dark:text-primary-400">
            {formatRupiah(r.nominal)}
          </span>
        ),
      },
      {
        key: "catatan",
        header: "Catatan",
        accessor: (r) => r.catatan || "-",
        cell: (r) => <span className="text-xs text-neutral-500">{r.catatan || "-"}</span>,
      },
      {
        key: "action",
        header: "Aksi",
        align: "center",
        width: "70px",
        cell: (r) => (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => handleRemoveAlokasi(r.id)}
            className="text-danger-600 hover:bg-danger-50"
          >
            <Trash2 className="size-4" />
          </Button>
        ),
      },
    ],
    []
  );

  // Columns for Baris table
  const barisColumns = useMemo<DataTableColumn<ClaimBaris>[]>(
    () => [
      {
        key: "no_invoice",
        header: "No Invoice",
        primary: true,
        accessor: (r) => r.no_invoice || "-",
        width: "150px",
        cell: (r) => <span className="font-mono text-xs font-bold">{r.no_invoice || "-"}</span>,
      },
      {
        key: "tgl_invoice",
        header: "Tanggal Invoice",
        accessor: (r) => r.tgl_invoice || "-",
        width: "120px",
        cell: (r) => <span className="text-xs text-neutral-600 dark:text-neutral-400">{r.tgl_invoice || "-"}</span>,
      },
      {
        key: "outlet_name",
        header: "Nama Outlet",
        accessor: (r) => r.outlet_name || "-",
        cell: (r) => (
          <div>
            <span className="text-xs text-neutral-900 dark:text-neutral-100">{r.outlet_name || "-"}</span>
            {r.outlet_code && <span className="ml-1 text-[11px] text-neutral-400">({r.outlet_code})</span>}
          </div>
        ),
      },
      {
        key: "dpp_distributor",
        header: "DPP Distributor",
        accessor: (r) => r.dpp_distributor || 0,
        align: "right",
        width: "140px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-600 dark:text-neutral-400">
            {r.dpp_distributor != null ? formatRupiah(r.dpp_distributor) : "-"}
          </span>
        ),
      },
      {
        key: "ppn_distributor",
        header: "PPN Distributor",
        accessor: (r) => r.ppn_distributor || 0,
        align: "right",
        width: "130px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-500">
            {r.ppn_distributor != null ? formatRupiah(r.ppn_distributor) : "-"}
          </span>
        ),
      },
      {
        key: "amount_diajukan",
        header: "Diajukan",
        accessor: (r) => r.amount_diajukan || 0,
        align: "right",
        width: "140px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-primary-600 dark:text-primary-400">
            {r.amount_diajukan != null ? formatRupiah(r.amount_diajukan) : "-"}
          </span>
        ),
      },
      {
        key: "amount_approved",
        header: "Disetujui",
        accessor: (r) => r.amount_approved || 0,
        align: "right",
        width: "140px",
        cell: (r) => (
          <span className="font-mono text-xs font-bold text-success-600 dark:text-success-400">
            {r.amount_approved != null ? formatRupiah(r.amount_approved) : "-"}
          </span>
        ),
      },
    ],
    []
  );

  if (isLoading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <div className="text-xs text-neutral-500">Memuat detail klaim...</div>
      </div>
    );
  }

  if (isError || !claim) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" size="sm" onClick={() => navigate("/claim")}>
          <ArrowLeft className="mr-2 size-4" />
          Kembali ke Daftar Klaim
        </Button>
        <ErrorState
          message={error instanceof Error ? error.message : "Data klaim tidak dapat dimuat."}
          onRetry={() => refetch()}
        />
      </div>
    );
  }

  const sisaClaim = Math.max(0, claim.total_claim - (claim.total_alokasi || 0));

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate("/claim")}
            className="size-9 p-0"
          >
            <ArrowLeft className="size-5" />
          </Button>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-neutral-900 dark:text-white">
                {claim.no_claim}
              </h1>
              <StatusBadge status={claim.status} />
              <span className="rounded-md bg-neutral-100 px-2 py-0.5 text-xs font-semibold text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
                Principal: {statusLabel(String(claim.status_principal || (claim as any).principal_status || "BELUM_DIAJUKAN"))}
              </span>
            </div>
            <p className="text-xs text-neutral-500">
              Tanggal Klaim: {claim.tgl_claim || "-"} • Periode: {claim.periode_claim || "-"} • Dibuat: {claim.created_at ? new Date(claim.created_at).toLocaleString("id-ID") : "-"}
            </p>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            onClick={() => {
              setPStatus((claim.status_principal || (claim as any).principal_status || "DISETUJUI") as PrincipalStatus);
              setPApprovedAmount(String(claim.amount_approved_principal ?? claim.total_claim ?? ""));
              setIsPrincipalModalOpen(true);
            }}
            className="flex items-center gap-2"
          >
            <Edit3 className="size-4" />
            <span>Update Status Principal</span>
          </Button>

          {claim.status === "DRAFT" && (
            <Button
              onClick={handleSubmit}
              disabled={isSubmitting}
              className="flex items-center gap-2 shadow-xs"
            >
              <Send className="size-4" />
              <span>Submit Claim</span>
            </Button>
          )}

          {claim.status === "SUBMITTED" && canApprove && (
            <>
              {isMaker && (
                <div className="flex items-center gap-1.5 rounded-lg bg-amber-50 px-3 py-1.5 text-xs text-amber-700 dark:bg-amber-950/30 dark:text-amber-300">
                  <Info className="size-4 shrink-0" />
                  <span>Anda pembuat claim ini (tidak dapat approve milik sendiri).</span>
                </div>
              )}
              <Button
                variant="outline"
                onClick={handleReject}
                disabled={isSubmitting || isMaker}
                className="flex items-center gap-2 border-danger-200 text-danger-700 hover:bg-danger-50"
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
                <span>Approve Claim</span>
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

      {/* Financial Formula D7 Breakdown Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">DPP (Dasar Pengenaan Pajak)</div>
          <div className="mt-1 font-mono text-2xl font-bold text-neutral-900 dark:text-white">
            {formatRupiah(claim.dpp)}
          </div>
          <div className="mt-1 text-xs text-neutral-500">Nilai murni promosi</div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">PPN (+) & PPh (-)</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="font-mono text-lg font-semibold text-neutral-700 dark:text-neutral-300">
              +{formatRupiah(claim.ppn)}
            </span>
            <span className="font-mono text-sm font-semibold text-danger-600">
              -{formatRupiah(claim.pph)}
            </span>
          </div>
          <div className="mt-1 text-xs text-neutral-500">Formula perpajakan resmi</div>
        </div>

        <div className="rounded-xl border border-primary-200 bg-primary-50/40 p-4 shadow-xs dark:border-primary-900/40 dark:bg-primary-950/20">
          <div className="flex items-center justify-between text-xs text-primary-700 dark:text-primary-300">
            <span className="font-semibold">Total Claim (Formula D7)</span>
            <Calculator className="size-4" />
          </div>
          <div className="mt-1 font-mono text-2xl font-bold text-primary-600 dark:text-primary-400">
            {formatRupiah(claim.total_claim)}
          </div>
          <div className="mt-1 text-xs text-primary-700/80 dark:text-primary-400/80">
            {claim.ppn_type === "MIXED"
              ? "Agregasi Multi-Program (MIXED)"
              : claim.ppn_type === "PPN_DIRECT"
                ? "PPN Direct (PPN Claim = Rp 0, PPh terpisah)"
                : claim.ppn_type === "TANPA_PPN"
                  ? "Tanpa PPN (DPP - PPh, Non-PPN)"
                  : claim.ppn_type === "PPN_MASUKAN_SELL_OUT_FFI"
                    ? "PPN Masukan Sell Out FFI (DPP + PPN - PPh)"
                    : "DPP + PPN - PPh (Read-Only)"}
          </div>
        </div>

        <div className="rounded-xl border border-neutral-200/80 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="text-xs text-neutral-500">Disetujui Principal</div>
          <div className="mt-1 font-mono text-2xl font-bold text-success-600 dark:text-success-400">
            {claim.amount_approved_principal ? formatRupiah(claim.amount_approved_principal) : "-"}
          </div>
          <div className="mt-1 text-xs text-neutral-500">
            {claim.amount_approved_principal
              ? `Selisih: ${formatRupiah(claim.amount_approved_principal - claim.total_claim)}`
              : "Menunggu verifikasi principal"}
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="rounded-xl border border-neutral-200 bg-white p-5 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex border-b border-neutral-200 pb-3 dark:border-neutral-800">
          <div className="flex gap-2">
            <Button
              variant={activeTab === "program" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("program")}
              className="gap-2 text-xs"
            >
              <FileSpreadsheet className="size-3.5" />
              <span>Program Terkait ({claim.programs?.length || 0})</span>
            </Button>
            <Button
              variant={activeTab === "alokasi" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("alokasi")}
              className="gap-2 text-xs"
            >
              <Link2 className="size-3.5" />
              <span>Alokasi Realisasi ({claim.alokasi?.length || 0})</span>
            </Button>
            <Button
              variant={activeTab === "baris" ? "default" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("baris")}
              className="gap-2 text-xs"
            >
              <Building className="size-3.5" />
              <span>Rincian Outlet ({claim.baris?.length || 0})</span>
            </Button>
          </div>
        </div>

        <div className="mt-4">
          {activeTab === "program" && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs text-neutral-500">
                  Klaim ini menaungi program promosi berikut (klik badge untuk ke detail Master Promo).
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {claim.programs?.map((prog) => (
                    <Link
                      key={`promo-badge-${prog.promo_id}`}
                      to={`/promo/master/${prog.promo_id}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-primary-300 bg-primary-50/70 px-2.5 py-1 text-xs font-semibold text-primary-800 hover:bg-primary-100 dark:border-primary-800 dark:bg-primary-950/40 dark:text-primary-200"
                    >
                      <span className="font-mono">{prog.kode_promo || "-"}</span>
                      <span className="text-[11px] font-normal">({formatRupiah(prog.nominal)})</span>
                      <ExternalLink className="size-3" />
                    </Link>
                  ))}
                  {claim.cn_links?.map((cnl) => (
                    <Link
                      key={`cn-badge-${cnl.id}`}
                      to={`/cn/${cnl.id}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50/70 px-2.5 py-1 text-xs font-semibold text-emerald-800 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200"
                    >
                      <span className="font-mono">CN {cnl.no_cn}</span>
                      <span className="text-[11px] font-normal">({formatRupiah(cnl.nominal)})</span>
                      <ExternalLink className="size-3" />
                    </Link>
                  ))}
                </div>
              </div>
              <DataTable
                rows={claim.programs || []}
                columns={programColumns}
                selectable={false}
                searchable={false}
                pageSize={Infinity}
              />
              <div className="px-1 text-xs text-neutral-500">
                Menampilkan{" "}
                <span className="font-semibold text-neutral-800 dark:text-neutral-200">
                  {claim.programs?.length || 0}
                </span>{" "}
                program
              </div>
            </div>
          )}

          {activeTab === "alokasi" && (
            <div className="space-y-2">
              <div className="mb-2 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h3 className="text-sm font-bold text-neutral-900 dark:text-white">
                    Penautan Alokasi ke Realisasi Kwitansi
                  </h3>
                  <p className="text-xs text-neutral-500">
                    Total dialokasikan: {formatRupiah(claim.total_alokasi || 0)} • Sisa klaim bebas:{" "}
                    {formatRupiah(sisaClaim)}
                  </p>
                </div>
                <Button
                  onClick={() => setIsAlokasiOpen(true)}
                  disabled={sisaClaim <= 0}
                  className="flex items-center gap-2 text-xs"
                >
                  <Sparkles className="size-4" />
                  <span>Tautkan Alokasi Realisasi</span>
                </Button>
              </div>

              <DataTable
                rows={claim.alokasi || []}
                columns={alokasiColumns}
                selectable={false}
                searchable={false}
                pageSize={Infinity}
              />
              <div className="px-1 text-xs text-neutral-500">
                Menampilkan{" "}
                <span className="font-semibold text-neutral-800 dark:text-neutral-200">
                  {claim.alokasi?.length || 0}
                </span>{" "}
                alokasi
              </div>
            </div>
          )}

          {activeTab === "baris" && (
            <div className="space-y-2">
              <div className="text-xs text-neutral-500">
                Daftar rincian tagihan faktur/outlet distributor.
              </div>
              <DataTable
                rows={claim.baris || []}
                columns={barisColumns}
                selectable={false}
                searchable={false}
                pageSize={Infinity}
              />
              <div className="px-1 text-xs text-neutral-500">
                Menampilkan{" "}
                <span className="font-semibold text-neutral-800 dark:text-neutral-200">
                  {claim.baris?.length || 0}
                </span>{" "}
                data
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Alokasi Modal */}
      <ClaimAlokasiModal
        claimId={claim.id}
        isOpen={isAlokasiOpen}
        onClose={() => setIsAlokasiOpen(false)}
        onSuccess={() => refetch()}
        sisaClaim={sisaClaim}
      />

      {/* Principal Status Update Modal */}
      {isPrincipalModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-neutral-200 bg-white p-6 shadow-2xl dark:border-neutral-800 dark:bg-neutral-900">
            <h3 className="text-base font-bold text-neutral-900 dark:text-white">
              Update Status Persetujuan Principal
            </h3>
            <p className="mt-1 text-xs text-neutral-500">
              Perbarui progres respon verifikasi dan nominal yang disetujui prinsipal.
            </p>

            <form onSubmit={handleSavePrincipalStatus} className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                  Status Prinsipal
                </label>
                <select
                  value={pStatus}
                  onChange={(e) => setPStatus(e.target.value as PrincipalStatus)}
                  className="w-full rounded-xl border border-neutral-200 p-2.5 text-xs dark:border-neutral-700 dark:bg-neutral-800 dark:text-white"
                >
                  <option value="BELUM_DIAJUKAN">Belum Diajukan</option>
                  <option value="DIAJUKAN">Diajukan ke Principal</option>
                  <option value="DIVERIFIKASI">Sedang Diverifikasi</option>
                  <option value="DISETUJUI">Disetujui (Approved)</option>
                  <option value="DITOLAK">Ditolak (Rejected)</option>
                </select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                  Nominal Disetujui Principal (Rp)
                </label>
                <Input
                  type="number"
                  min="0"
                  step="any"
                  value={pApprovedAmount}
                  onChange={(e) => setPApprovedAmount(e.target.value)}
                  placeholder="0"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                  Tanggal Tanggapan / Persetujuan
                </label>
                <Input
                  type="date"
                  value={pTglSetuju}
                  onChange={(e) => setPTglSetuju(e.target.value)}
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                  Catatan dari Principal
                </label>
                <textarea
                  value={pCatatan}
                  onChange={(e) => setPCatatan(e.target.value)}
                  placeholder="Contoh: Disetujui penuh / Potongan klaim biaya materai..."
                  className="w-full rounded-xl border border-neutral-200 p-2.5 text-xs dark:border-neutral-700 dark:bg-neutral-800 dark:text-white"
                  rows={3}
                />
              </div>

              <div className="mt-4 flex justify-end gap-2 border-t border-neutral-100 pt-3 dark:border-neutral-800">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setIsPrincipalModalOpen(false)}
                >
                  Batal
                </Button>
                <Button type="submit" size="sm" disabled={isSubmitting}>
                  Simpan Perubahan
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
