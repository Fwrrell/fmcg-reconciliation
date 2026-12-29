import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  ExternalLink,
  FileCheck2,
  Loader2,
  Send,
  X,
} from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { FormLabel, Textarea } from "@/components/ui/form";
import {
  SearchableSelect,
  type SearchableSelectOption,
} from "@/components/ui/searchable-select";
import { SettleModal } from "@/components/easyui/settle-modal";
import { useAuthStore } from "@/store/useAuthStore";
import { can, roleFor } from "@/lib/permissions";
import {
  PPN_TYPE_LABEL,
  PPN_TYPE_OPTIONS,
  computeTaxBreakdown,
  formatRupiah,
} from "@/lib/promo";
import { getTaxOptions, type TaxOptionsResponse } from "@/services/admin";
import { listClaims } from "@/services/claim";
import {
  approveImportBatch,
  bulkUpdateImportRowsTax,
  cancelImportBatch,
  getImportBatch,
  listImportBatchRows,
  postImportBatch,
  rejectImportBatch,
  searchMasterPromos,
  submitImportBatch,
  updateImportRow,
  type ImportBatchDetail,
  type ImportRowItem,
} from "@/services/promo";
import type { Claim } from "@/types/finance";
import type { MasterPromo, PpnType } from "@/types/promo";

export default function ImportReviewPage() {
  const { batchId } = useParams<{ batchId: string }>();
  const user = useAuthStore((s) => s.user);
  const activeDivisionId = useAuthStore((s) => s.activeDivisionId) ?? "";
  const divisions = useAuthStore((s) => s.divisions);
  const role = roleFor(divisions, activeDivisionId);
  const isAdminUser =
    Boolean(user?.is_admin) || role === "ADMIN" || role === "SUPERADMIN";
  const canApproveBatch = can(role, "approval.write");

  const [activeTab, setActiveTab] = useState<
    "ALL" | "VALID" | "WARNING" | "ERROR" | "IGNORED"
  >("ALL");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [posting, setPosting] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [approving, setApproving] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [rejectError, setRejectError] = useState<string | null>(null);
  const [confirmPostOpen, setConfirmPostOpen] = useState(false);
  const [rowUpdatingId, setRowUpdatingId] = useState<string | null>(null);
  const [br4ShortageMsg, setBr4ShortageMsg] = useState<string | null>(null);
  const [br4Shortages, setBr4Shortages] = useState<
    { no_cn: string; remaining: number; requested: number; shortage: number }[]
  >([]);
  const [overrideReason, setOverrideReason] = useState("");
  const [dcvMismatchMsg, setDcvMismatchMsg] = useState<string | null>(null);
  const [dcvUseSumAlokasi, setDcvUseSumAlokasi] = useState(false);
  const [fr66ConfirmMsg, setFr66ConfirmMsg] = useState<string | null>(null);
  const [fr66Warnings, setFr66Warnings] = useState<
    { no_claim: string; ceiling: number; projected_total: number; excess_amount: number }[]
  >([]);
  const [postedJenis, setPostedJenis] = useState<("CN" | "TF")[] | null>(null);
  const [claimSearch, setClaimSearch] = useState("");
  const [debouncedClaimSearch, setDebouncedClaimSearch] = useState("");
  const [selectedRowIds, setSelectedRowIds] = useState<string[]>([]);
  const [bulkPpnType, setBulkPpnType] = useState<PpnType | "">("");
  const [bulkPphRateId, setBulkPphRateId] = useState<string>("");
  const [bulkTaxApplying, setBulkTaxApplying] = useState(false);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedClaimSearch(claimSearch);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [claimSearch]);

  const {
    data: batch,
    isLoading: loadingBatch,
    refetch: refetchBatch,
  } = useQuery<ImportBatchDetail>({
    queryKey: ["import-batch", batchId],
    enabled: Boolean(batchId),
    queryFn: () => getImportBatch(batchId!),
  });

  const {
    data: rowsResponse,
    isLoading: loadingRows,
    refetch: refetchRows,
  } = useQuery({
    queryKey: ["import-batch-rows", batchId, page, pageSize],
    enabled: Boolean(batchId),
    queryFn: () => listImportBatchRows(batchId!, page, pageSize),
  });

  const rows = rowsResponse?.data ?? [];
  const meta = rowsResponse?.meta ?? {
    page: 1,
    size: pageSize,
    total: batch?.total_rows ?? 0,
    total_pages: 1,
  };

  const isKwitansiBp = batch?.file_type === "KWITANSI_BP";
  const isFcid =
    batch?.file_type === "PROMO_FCID" ||
    batch?.file_type === "PROMO_BP" ||
    batch?.file_type === "FCID_MONITORING";
  const isDcvPayment = batch?.file_type === "PEMBAYARAN_DCV";
  const isStagedForQuery = batch?.status === "STAGED";

  const { data: taxOptions } = useQuery<TaxOptionsResponse>({
    queryKey: ["tax-options", batch?.division_id],
    enabled: Boolean(batch?.division_id && (isKwitansiBp || isFcid)),
    queryFn: () => getTaxOptions(batch!.division_id),
  });

  const pphRates = taxOptions?.pph_rates ?? [];
  const ppnTypes = taxOptions?.ppn_types?.length
    ? taxOptions.ppn_types
    : PPN_TYPE_OPTIONS;
  const effectivePpnRate = taxOptions?.effective_ppn_rate ?? 11;
  const defaultPphRateId =
    pphRates.find((rate) => rate.is_default)?.id ?? pphRates[0]?.id ?? "";
  const { data: masterPromos = [] } = useQuery<MasterPromo[]>({
    queryKey: ["import-kwitansi-master-promos", batch?.division_id],
    enabled: Boolean(isKwitansiBp && batch?.division_id && isStagedForQuery),
    queryFn: () =>
      searchMasterPromos(batch!.division_id, "", {
        for_assign: true,
        assign_context: "entri",
        size: 200,
      }),
  });

  const masterPromoOptions: SearchableSelectOption[] = masterPromos.map((p) => ({
    value: p.id,
    label: `${p.kode_promo} — ${p.nama_promo}`,
    sublabel: p.jenis_promo.replaceAll("_", " "),
    keywords: `${p.kode_promo} ${p.nama_promo}`,
  }));

  const { data: claimsResponse } = useQuery({
    queryKey: ["import-dcv-claims", batch?.division_id, debouncedClaimSearch],
    enabled: Boolean(isDcvPayment && batch?.division_id && isStagedForQuery),
    queryFn: () =>
      listClaims({
        division_id: batch!.division_id,
        for_assign: true,
        q: debouncedClaimSearch.trim() || undefined,
        size: 100,
      }),
  });

  const claimOptions: SearchableSelectOption[] = (claimsResponse?.data ?? []).map(
    (c: Claim) => ({
      value: c.id,
      label: `${c.no_claim} — ${formatRupiah(c.total_claim)}`,
      sublabel: `Sisa CN: ${formatRupiah(c.cn_remaining ?? c.total_claim)}`,
      keywords: `${c.no_claim}`,
    }),
  );

  const handleToggleIgnore = async (row: ImportRowItem) => {
    if (!batchId) return;
    setRowUpdatingId(row.id);
    setActionError(null);
    try {
      await updateImportRow(batchId, row.id, {
        is_ignored: !row.is_ignored,
      });
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      setActionError(
        err?.response?.data?.error?.message ||
          err?.response?.data?.message ||
          "Gagal mengubah status baris.",
      );
    } finally {
      setRowUpdatingId(null);
    }
  };

  const handleUpdateRowTax = async (
    row: ImportRowItem,
    changes: { ppn_type?: PpnType; pph_rate_id?: string | null },
  ) => {
    if (!batchId) return;
    setRowUpdatingId(row.id);
    setActionError(null);
    try {
      await updateImportRow(batchId, row.id, changes);
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      setActionError(
        err?.response?.data?.error?.message ||
          err?.response?.data?.message ||
          "Gagal memperbarui pengaturan pajak baris.",
      );
    } finally {
      setRowUpdatingId(null);
    }
  };

  const handleBulkTaxApply = async (scope: "selected" | "all") => {
    if (!batchId) return;
    if (!bulkPpnType && !bulkPphRateId) {
      setActionError("Pilih Jenis PPN atau Tarif PPh terlebih dahulu.");
      return;
    }
    if (scope === "selected" && selectedRowIds.length === 0) {
      setActionError("Pilih minimal satu baris pada tabel.");
      return;
    }
    setBulkTaxApplying(true);
    setActionError(null);
    try {
      const payload: {
        row_ids?: string[];
        ppn_type?: PpnType;
        pph_rate_id?: string | null;
      } = {};
      if (scope === "selected") {
        payload.row_ids = selectedRowIds;
      }
      if (bulkPpnType) {
        payload.ppn_type = bulkPpnType;
      }
      if (bulkPphRateId) {
        payload.pph_rate_id = bulkPphRateId;
      }
      const res = await bulkUpdateImportRowsTax(batchId, payload);
      setActionSuccess(
        `Pengaturan pajak berhasil diterapkan ke ${res.updated_count} baris.`,
      );
      setSelectedRowIds([]);
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      setActionError(
        err?.response?.data?.error?.message ||
          err?.response?.data?.message ||
          "Gagal menerapkan pajak massal.",
      );
    } finally {
      setBulkTaxApplying(false);
    }
  };

  const handleAssignMasterPromo = async (
    row: ImportRowItem,
    promoId: string,
  ) => {
    if (!batchId) return;
    setRowUpdatingId(row.id);
    setActionError(null);
    try {
      await updateImportRow(batchId, row.id, {
        resolved_promo_id: promoId || null,
      });
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      setActionError(
        err?.response?.data?.error?.message ||
          err?.response?.data?.message ||
          "Gagal menghubungkan baris ke Master Promo.",
      );
    } finally {
      setRowUpdatingId(null);
    }
  };

  const handleAssignClaim = async (row: ImportRowItem, claimId: string) => {
    if (!batchId) return;
    setRowUpdatingId(row.id);
    setActionError(null);
    try {
      await updateImportRow(batchId, row.id, {
        resolved_claim_id: claimId || null,
      });
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      setActionError(
        err?.response?.data?.error?.message ||
          err?.response?.data?.message ||
          "Gagal menghubungkan baris ke Klaim.",
      );
    } finally {
      setRowUpdatingId(null);
    }
  };

  const handlePostBatch = async (options?: {
    withOverride?: boolean;
    useSumAlokasi?: boolean;
    confirmOverClaim?: boolean;
  }) => {
    if (!batchId) return;
    const withOverride = Boolean(options?.withOverride);
    const effectiveUseSumAlokasi = options?.useSumAlokasi ?? dcvUseSumAlokasi;
    const confirmOverClaim = Boolean(options?.confirmOverClaim);

    if (options?.useSumAlokasi !== undefined) {
      setDcvUseSumAlokasi(options.useSumAlokasi);
    }

    setPosting(true);
    setActionError(null);
    setActionSuccess(null);
    if (!withOverride) {
      setBr4ShortageMsg(null);
      setBr4Shortages([]);
    }
    setDcvMismatchMsg(null);
    setFr66ConfirmMsg(null);
    setFr66Warnings([]);
    try {
      const postOptions: {
        allow_over_usage?: boolean;
        override_reason?: string;
        use_sum_alokasi?: boolean;
        confirm_over_claim?: boolean;
      } = {};
      if (withOverride) {
        postOptions.allow_over_usage = true;
        postOptions.override_reason = overrideReason.trim();
      }
      if (effectiveUseSumAlokasi) {
        postOptions.use_sum_alokasi = true;
      }
      if (confirmOverClaim) {
        postOptions.confirm_over_claim = true;
      }
      const res = await postImportBatch(
        batchId,
        Object.keys(postOptions).length > 0 ? postOptions : undefined,
      );
      if (res.created_usages && res.created_usages > 0) {
        setActionSuccess(
          withOverride
            ? "Sukses! Batch BR4 diposting dengan Override Admin menjadi 1 dokumen CN Terpakai."
            : "Sukses! Batch BR4 berhasil diposting menjadi 1 dokumen CN Terpakai.",
        );
      } else if (
        isDcvPayment ||
        res.created_cns !== undefined ||
        res.skipped_cns !== undefined
      ) {
        setPostedJenis(res.created_jenis ?? null);
        setActionSuccess(
          `Sukses! Batch Pembayaran DCV berhasil diposting (${res.created_cns ?? 0} CN/TF baru, ${res.created_alokasi ?? 0} alokasi klaim, ${res.skipped_cns ?? 0} dilewati).`,
        );
      } else {
        const updatedPart =
          res.updated_promos && res.updated_promos > 0
            ? `, ${res.updated_promos} diperbarui`
            : "";
        const skippedPart =
          res.skipped_promos && res.skipped_promos > 0
            ? `, ${res.skipped_promos} dilewati (budget terkunci)`
            : "";
        setActionSuccess(
          `Sukses! Batch berhasil diposting (${res.created_promos} master promo baru${updatedPart}${skippedPart}, ${res.created_entries} entri promo berhasil disimpan).`,
        );
      }
      setConfirmPostOpen(false);
      setBr4ShortageMsg(null);
      setBr4Shortages([]);
      setOverrideReason("");
      setDcvMismatchMsg(null);
      setDcvUseSumAlokasi(false);
      setFr66ConfirmMsg(null);
      setFr66Warnings([]);
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      const errCode = err?.response?.data?.error?.code;
      const errMsg =
        err?.response?.data?.message ||
        err?.response?.data?.error?.message ||
        "Gagal memposting data impor ke sistem.";
      if (errCode === "CN_SALDO_TIDAK_CUKUP") {
        setBr4ShortageMsg(errMsg);
        setBr4Shortages(err?.response?.data?.error?.details?.shortages || []);
      } else if (errCode === "DCV_AMOUNT_MISMATCH") {
        setDcvMismatchMsg(errMsg);
      } else if (errCode === "CLAIM_ALLOCATION_WARNING_CONFIRM_REQUIRED") {
        setFr66ConfirmMsg(errMsg);
        setFr66Warnings(err?.response?.data?.error?.details?.warnings || []);
      }
      setActionError(errMsg);
    } finally {
      setPosting(false);
    }
  };

  const getErrorMessage = (err: any, fallback: string) =>
    err?.response?.data?.error?.message ||
    err?.response?.data?.message ||
    fallback;

  const handleCancelBatch = async () => {
    if (!batchId) return;
    const isPending = batch?.status === "PENDING_APPROVAL";
    if (
      !window.confirm(
        isPending
          ? "Batalkan pengajuan batch ini? Batch akan dikeluarkan dari antrean approval."
          : "Batalkan batch impor ini? Seluruh data staging akan dibatalkan.",
      )
    ) {
      return;
    }
    setCancelling(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      await cancelImportBatch(batchId);
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      setActionError(getErrorMessage(err, "Gagal membatalkan batch impor."));
    } finally {
      setCancelling(false);
    }
  };

  const handleSubmitBatch = async () => {
    if (!batchId) return;
    setSubmitting(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      await submitImportBatch(batchId);
      setActionSuccess(
        "Batch Monitoring FCID berhasil diajukan ke antrean approval admin.",
      );
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      setActionError(
        getErrorMessage(err, "Gagal mengajukan batch ke antrean approval."),
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleApproveBatch = async () => {
    if (!batchId) return;
    setApproving(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      const res = await approveImportBatch(batchId);
      setActionSuccess(
        `Batch disetujui dan berhasil diposting (${res.created_promos} master promo baru, ${res.updated_promos ?? 0} diperbarui, ${res.skipped_promos ?? 0} dilewati).`,
      );
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      setActionError(
        getErrorMessage(err, "Gagal menyetujui dan memposting batch."),
      );
    } finally {
      setApproving(false);
    }
  };

  const handleRejectBatch = async () => {
    if (!batchId) return;
    if (rejectReason.trim().length < 10) {
      setRejectError("Alasan penolakan minimal 10 karakter.");
      return;
    }
    setRejecting(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      await rejectImportBatch(batchId, rejectReason.trim());
      setRejectOpen(false);
      setRejectReason("");
      setRejectError(null);
      setActionSuccess("Batch Monitoring FCID berhasil ditolak.");
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      setActionError(getErrorMessage(err, "Gagal menolak batch."));
    } finally {
      setRejecting(false);
    }
  };

  if (loadingBatch) {
    return (
      <div className="flex h-64 items-center justify-center">
        <Loader2 className="size-8 animate-spin text-ink-8" />
      </div>
    );
  }

  if (!batch) {
    return (
      <div className="space-y-4">
        <PageHeader title="Batch tidak ditemukan" />
        <p className="text-sm text-ink-10">
          Batch dengan ID tersebut tidak dapat ditemukan atau telah dibatalkan.
        </p>
        <Link
          to="/import"
          className="inline-flex h-9 items-center rounded-lg border border-line bg-panel px-4 text-sm text-ink-12"
        >
          Kembali ke Unggah Dokumen
        </Link>
      </div>
    );
  }

  const isBr4 = batch.file_type === "CN_BR4";
  const isStaged = batch.status === "STAGED";
  const isPendingApproval = batch.status === "PENDING_APPROVAL";
  const isRejected = batch.status === "REJECTED";
  const isPosted = batch.status === "POSTED";
  const ownSubmission =
    Boolean(user?.id) &&
    (batch.submitted_by === user?.id || batch.created_by === user?.id);
  const canActOnBatch =
    canApproveBatch && (!ownSubmission || Boolean(user?.is_admin));
  const createdPromos = (batch.summary as any)?.created_promos ?? 0;
  const updatedPromos = (batch.summary as any)?.updated_promos ?? 0;
  const skippedPromos = (batch.summary as any)?.skipped_promos ?? 0;
  const createdEntries = (batch.summary as any)?.created_entries ?? 0;
  const createdUsages = (batch.summary as any)?.created_usages ?? 0;
  const createdUsageId = (batch.summary as any)?.usage_id as string | undefined;
  const createdCns = (batch.summary as any)?.created_cns ?? 0;
  const createdAlokasi = (batch.summary as any)?.created_alokasi ?? 0;
  const skippedCns = (batch.summary as any)?.skipped_cns ?? 0;
  const isZeroPosted =
    isPosted &&
    (isDcvPayment
      ? createdCns === 0 && skippedCns === 0
      : createdPromos === 0 &&
        updatedPromos === 0 &&
        createdEntries === 0 &&
        createdUsages === 0);
  const canEditRows = isDcvPayment ? isStaged : isStaged || isZeroPosted;

  const summaryCreatedJenis = (batch.summary as { created_jenis?: unknown } | null)
    ?.created_jenis;
  const createdJenisList: string[] =
    postedJenis && postedJenis.length > 0
      ? postedJenis
      : Array.isArray(summaryCreatedJenis) && summaryCreatedJenis.length > 0
        ? summaryCreatedJenis.filter((j): j is string => j === "CN" || j === "TF")
        : Array.from(
            new Set(
              rows
                .filter((r) => !r.is_ignored)
                .map((r) => r.parsed_data?.jenis)
                .filter((j): j is string => j === "CN" || j === "TF"),
            ),
          );
  const hasDcvCn = createdJenisList.includes("CN");
  const hasDcvTf = createdJenisList.includes("TF");
  const showDcvCnLink = hasDcvCn || !hasDcvTf;
  const showDcvTfLink = hasDcvTf || !hasDcvCn;

  const renderDcvTargetLinks = () => (
    <>
      {showDcvCnLink && (
        <Link
          to="/pembayaran/cn"
          className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white whitespace-nowrap hover:opacity-90"
        >
          <ExternalLink className="size-3.5" />
          Buka Pembayaran CN
        </Link>
      )}
      {showDcvTfLink && (
        <Link
          to="/pembayaran/tf"
          className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white whitespace-nowrap hover:opacity-90"
        >
          <ExternalLink className="size-3.5" />
          Buka Pembayaran TF
        </Link>
      )}
    </>
  );

  const PROFILE_NAME_MAP: Record<string, string> = {
    KWITANSI_BP: "Import Kwitansi (No. BP)",
    FCID_MONITORING: "Monitoring FCID",
    PROMO_FCID: "Monitoring FCID",
    PEMBAYARAN_DCV: "Pembayaran Klaim DCV",
    VERMIS_GT: "Vermis GT",
    PROMO_VERMIS: "Vermis GT",
    RETUR_DIGITAL: "Nota Retur / Removal",
    NOTA_RETUR: "Nota Retur / Removal",
    CN_BR4: "Mutasi GL BR4",
  };

  const profileName =
    (batch.file_type && PROFILE_NAME_MAP[batch.file_type]) ||
    batch.file_type ||
    (batch as any).source_profile ||
    "Dokumen";

  // Filter rows by tab (on the currently loaded page)
  const filteredRows = rows.filter((r) => {
    if (activeTab === "ALL") return true;
    if (activeTab === "IGNORED") return r.is_ignored;
    if (r.is_ignored) return false;
    return r.validation_status === activeTab;
  });

  const totalRows = batch.total_rows ?? 0;
  const countValid = batch.valid_rows ?? 0;
  const countWarning = batch.warning_rows ?? 0;
  const countInvalid = batch.error_rows ?? 0;
  const countIgnored = rows.filter((r) => r.is_ignored).length;

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Review Data Import: ${profileName}`}
        description={`File: ${batch.filename} · Diupload: ${new Date(batch.created_at).toLocaleString("id-ID")}`}
        actions={
          <div className="flex items-center gap-2">
            <Link
              to="/import"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-panel px-3 text-sm text-ink-11 hover:text-ink-12"
            >
              <ArrowLeft className="size-4" />
              Ke Daftar Impor
            </Link>
            {(isStaged || isPendingApproval) && (
              <Button
                type="button"
                variant="outline"
                onClick={handleCancelBatch}
                disabled={
                  cancelling ||
                  posting ||
                  submitting ||
                  approving ||
                  rejecting
                }
                className="whitespace-nowrap text-xs text-[var(--status-rejected-text)]"
              >
                {cancelling
                  ? "Membatalkan..."
                  : isPendingApproval
                    ? "Batalkan Pengajuan"
                    : "Batalkan Batch"}
              </Button>
            )}
            {isStaged && isFcid && (
              <Button
                type="button"
                variant="default"
                onClick={() => void handleSubmitBatch()}
                disabled={
                  countValid + countWarning === 0 || submitting || cancelling
                }
                className="whitespace-nowrap"
              >
                {submitting ? (
                  <Loader2 className="mr-1.5 size-4 animate-spin" />
                ) : (
                  <Send className="mr-1.5 size-4" />
                )}
                {submitting ? "Mengajukan..." : "Ajukan Approval"} (
                {countValid + countWarning} Baris)
              </Button>
            )}
            {isStaged && !isFcid && (
              <Button
                type="button"
                variant="default"
                onClick={() => setConfirmPostOpen(true)}
                disabled={
                  (isBr4 || isKwitansiBp || isDcvPayment
                    ? countValid + countWarning === 0
                    : countValid === 0) ||
                  posting ||
                  cancelling
                }
                className="whitespace-nowrap"
              >
                <FileCheck2 className="mr-1.5 size-4" />
                Posting ke Sistem (
                {isBr4 || isKwitansiBp || isDcvPayment
                  ? countValid + countWarning
                  : countValid}{" "}
                Baris)
              </Button>
            )}
            {isPendingApproval && canApproveBatch && canActOnBatch && (
              <>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setRejectReason("");
                    setRejectError(null);
                    setRejectOpen(true);
                  }}
                  disabled={approving || rejecting || cancelling}
                  className="whitespace-nowrap text-[var(--status-rejected-text)]"
                >
                  <X className="mr-1.5 size-4" />
                  Tolak
                </Button>
                <Button
                  type="button"
                  variant="default"
                  onClick={() => void handleApproveBatch()}
                  disabled={approving || rejecting || cancelling}
                  className="whitespace-nowrap"
                >
                  {approving ? (
                    <Loader2 className="mr-1.5 size-4 animate-spin" />
                  ) : (
                    <Check className="mr-1.5 size-4" />
                  )}
                  {approving ? "Menyetujui..." : "Setujui & Posting"}
                </Button>
              </>
            )}
            {isZeroPosted && (
              <Button
                type="button"
                variant="default"
                onClick={() => setConfirmPostOpen(true)}
                disabled={posting}
              >
                <FileCheck2 className="mr-1.5 size-4" />
                Posting Ulang (Batch Belum Masuk)
              </Button>
            )}
          </div>
        }
      />

      {actionError && (
        <div className="flex flex-col gap-2 rounded-lg border border-[var(--status-rejected-border)] bg-[var(--status-rejected-tint)] p-3 text-xs text-[var(--status-rejected-text)] sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2">
            <AlertCircle className="size-4 shrink-0" />
            <span>{actionError}</span>
          </div>
          {actionError && !dcvMismatchMsg && !br4ShortageMsg && !fr66ConfirmMsg && (
            <div className="flex items-start gap-2 rounded-lg border border-[var(--status-rejected-border)] bg-[var(--status-rejected-tint)] p-3 text-xs text-[var(--status-rejected-text)]">
              <AlertCircle className="mt-0.5 size-4 shrink-0" />
              <span>{actionError}</span>
            </div>
          )}

          {fr66ConfirmMsg && (
            <div className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
              <div className="font-semibold">
                Peringatan Batas Tagihan Claim
              </div>
              <p>{fr66ConfirmMsg}</p>
              {fr66Warnings.length > 0 && (
                <ul className="list-disc pl-4 space-y-0.5 text-[11px]">
                  {fr66Warnings.map((w, idx) => (
                    <li key={idx}>
                      Claim <strong>{w.no_claim}</strong>: batas{" "}
                      {formatRupiah(w.ceiling)}, total alokasi akan menjadi{" "}
                      {formatRupiah(w.projected_total)} (lebih{" "}
                      {formatRupiah(w.excess_amount)}).
                    </li>
                  ))}
                </ul>
              )}
              <Button
                type="button"
                size="sm"
                disabled={posting}
                onClick={() => void handlePostBatch({ confirmOverClaim: true })}
                className="bg-amber-600 text-white hover:bg-amber-700 whitespace-nowrap"
              >
                Konfirmasi Over-Claim &amp; Posting
              </Button>
            </div>
          )}

          {dcvMismatchMsg && isDcvPayment && (
            <Button
              type="button"
              size="sm"
              disabled={posting}
              onClick={() => void handlePostBatch({ useSumAlokasi: true })}
              className="bg-amber-600 text-white hover:bg-amber-700 whitespace-nowrap"
            >
              Gunakan Total Paid (Σ Paid) sebagai Total CN
            </Button>
          )}
        </div>
      )}

      {actionSuccess && (
        <div className="flex flex-col gap-3 rounded-lg border border-[var(--status-approved-border)] bg-[var(--status-approved-tint)] p-4 text-xs text-[var(--status-approved-text)] sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="size-4 shrink-0" />
            <span>{actionSuccess}</span>
          </div>
          <div className="flex items-center gap-2">
            {isBr4 && (
              <Link
                to={
                  createdUsageId
                    ? `/cn-terpakai/${createdUsageId}`
                    : "/cn-terpakai"
                }
                className="inline-flex h-7 items-center gap-1 rounded bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white shadow-xs hover:opacity-90"
              >
                <ExternalLink className="size-3.5" />
                Buka Dokumen CN Terpakai
              </Link>
            )}
            {isDcvPayment && renderDcvTargetLinks()}
            {(batch.file_type === "PROMO_FCID" ||
              batch.file_type === "PROMO_BP" ||
              batch.file_type === "FCID_MONITORING") && (
              <Link
                to="/promo/master"
                className="inline-flex h-7 items-center gap-1 rounded bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white shadow-xs hover:opacity-90"
              >
                <ExternalLink className="size-3.5" />
                Buka Master Promo
              </Link>
            )}
            {(batch.file_type === "KWITANSI_BP" ||
              batch.file_type === "PROMO_VERMIS" ||
              batch.file_type === "VERMIS_GT" ||
              batch.file_type === "NOTA_RETUR" ||
              batch.file_type === "RETUR_DIGITAL") && (
              <>
                <Link
                  to="/promo/entri"
                  className="inline-flex h-7 items-center gap-1 rounded bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white shadow-xs hover:opacity-90"
                >
                  <ExternalLink className="size-3.5" />
                  Buka Entri Promo
                </Link>
                <Link
                  to="/promo/master"
                  className="inline-flex h-7 items-center gap-1 rounded border border-[var(--status-approved-border)] bg-panel px-3 text-xs font-semibold text-[var(--status-approved-text)] hover:bg-panel/80"
                >
                  Buka Master Promo
                </Link>
              </>
            )}
          </div>
        </div>
      )}

      {isPendingApproval && (
        <div className="rounded-xl border border-amber-300/60 bg-amber-500/10 p-4 text-xs text-amber-700 dark:text-amber-400">
          <div className="flex items-start gap-2">
            <Clock className="mt-0.5 size-4 shrink-0" />
            <div className="space-y-1">
              <div className="font-semibold">Menunggu Persetujuan Admin</div>
              <p>
                Batch ini diajukan oleh{" "}
                <strong>
                  {batch.submitted_by_name ||
                    batch.created_by_name ||
                    "pengguna"}
                </strong>
                {batch.submitted_at
                  ? ` pada ${new Date(batch.submitted_at).toLocaleString("id-ID")}`
                  : ""}
                . Data staging dikunci sampai admin menyetujui atau menolak.
              </p>
              {canApproveBatch && !canActOnBatch && (
                <p className="font-medium">
                  Anda pengaju batch ini. Persetujuan perlu dilakukan oleh
                  approver lain.
                </p>
              )}
            </div>
          </div>
        </div>
      )}

      {isRejected && (
        <div className="rounded-xl border border-[var(--status-rejected-border)] bg-[var(--status-rejected-tint)] p-4 text-xs text-[var(--status-rejected-text)]">
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 size-4 shrink-0" />
            <div className="space-y-1">
              <div className="font-semibold">Batch Ditolak</div>
              <p>
                Alasan: <strong>{batch.reject_reason || "-"}</strong>
              </p>
              {(batch.approved_by_name || batch.approved_at) && (
                <p>
                  Ditolak oleh{" "}
                  <strong>{batch.approved_by_name || "Admin"}</strong>
                  {batch.approved_at
                    ? ` pada ${new Date(batch.approved_at).toLocaleString("id-ID")}`
                    : ""}
                  .
                </p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Summary Cards */}
      <div className="grid gap-3 sm:grid-cols-5">
        <div className="rounded-xl border border-line bg-panel p-4">
          <span className="text-xs text-ink-10">Total Baris</span>
          <p className="mt-1 text-2xl font-semibold tabular text-ink-12">
            {totalRows}
          </p>
        </div>
        <div className="rounded-xl border border-[var(--status-approved-border)]/50 bg-[var(--status-approved-tint)]/30 p-4">
          <span className="text-xs text-[var(--status-approved-text)]">
            Valid (Siap Posting)
          </span>
          <p className="mt-1 text-2xl font-semibold tabular text-[var(--status-approved-text)]">
            {countValid}
          </p>
        </div>
        <div className="rounded-xl border border-amber-300/40 bg-amber-500/10 p-4">
          <span className="text-xs text-amber-500">Warning</span>
          <p className="mt-1 text-2xl font-semibold tabular text-amber-500">
            {countWarning}
          </p>
        </div>
        <div className="rounded-xl border border-[var(--status-rejected-border)]/50 bg-[var(--status-rejected-tint)]/30 p-4">
          <span className="text-xs text-[var(--status-rejected-text)]">
            Error
          </span>
          <p className="mt-1 text-2xl font-semibold tabular text-[var(--status-rejected-text)]">
            {countInvalid}
          </p>
        </div>
        <div className="rounded-xl border border-line bg-ink-2/40 p-4">
          <span className="text-xs text-ink-10">Diabaikan</span>
          <p className="mt-1 text-2xl font-semibold tabular text-ink-10">
            {countIgnored}
          </p>
        </div>
      </div>

      {isPosted &&
        (isZeroPosted ? (
          <div className="flex flex-col gap-3 rounded-xl border border-amber-300/60 bg-amber-500/10 p-4 text-xs text-amber-700 dark:text-amber-400 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-2">
              <AlertCircle className="size-4 shrink-0 text-amber-500" />
              <div>
                <span className="font-semibold">
                  Perhatian (Batch Belum Masuk):{" "}
                </span>
                {isDcvPayment
                  ? "Batch ini berstatus POSTED namun belum ada CN/TF yang tersimpan (0 CN/TF, 0 alokasi)."
                  : "Batch ini berstatus POSTED namun belum ada master promo maupun entri promo yang tersimpan (0 master promo, 0 entri)."}{" "}
                Klik tombol di kanan untuk memposting ulang ke database.
              </div>
            </div>
            <Button
              type="button"
              variant="default"
              size="sm"
              onClick={() => setConfirmPostOpen(true)}
              disabled={posting}
              className="shrink-0"
            >
              <FileCheck2 className="mr-1.5 size-3.5" />
              Posting Ulang (Batch Belum Masuk)
            </Button>
          </div>
        ) : (
          <div className="flex flex-col gap-3 rounded-xl border border-[var(--status-approved-border)] bg-[var(--status-approved-tint)] p-4 text-xs text-[var(--status-approved-text)] sm:flex-row sm:items-center sm:justify-between">
            <div>
              <span className="font-semibold">Batch Telah Diposting: </span>
              {isDcvPayment ? (
                <>
                  Semua data pembayaran DCV yang valid telah diposting (
                  {createdCns} CN/TF baru, {createdAlokasi} alokasi klaim,{" "}
                  {skippedCns} dilewati).
                </>
              ) : (
                <>
                  Semua entri valid dalam batch ini telah resmi tersimpan dalam
                  database promo &amp; klaim (
                  {(!isKwitansiBp || createdPromos > 0) && (
                    <>
                      {createdPromos} master promo baru
                      {updatedPromos > 0 ? `, ${updatedPromos} diperbarui` : ""}
                      {skippedPromos > 0 ? `, ${skippedPromos} dilewati` : ""},{" "}
                    </>
                  )}
                  {createdEntries} entri).
                </>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {isDcvPayment && renderDcvTargetLinks()}
              {isBr4 && (
                <Link
                  to={
                    createdUsageId
                      ? `/cn-terpakai/${createdUsageId}`
                      : "/cn-terpakai"
                  }
                  className="inline-flex h-7 items-center gap-1 rounded bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white shadow-xs hover:opacity-90"
                >
                  <ExternalLink className="size-3.5" />
                  Buka Dokumen CN Terpakai
                </Link>
              )}
            {(batch.file_type === "PROMO_FCID" ||
                batch.file_type === "PROMO_BP" ||
                batch.file_type === "FCID_MONITORING") && (
                <Link
                  to="/promo/master"
                  className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white shadow-xs hover:opacity-90"
                >
                  <ExternalLink className="size-3.5" />
                  Lihat di Master Promo
                </Link>
              )}
              {(batch.file_type === "KWITANSI_BP" ||
                batch.file_type === "PROMO_VERMIS" ||
                batch.file_type === "VERMIS_GT" ||
                batch.file_type === "NOTA_RETUR" ||
                batch.file_type === "RETUR_DIGITAL") && (
                <>
                  <Link
                    to="/promo/entri"
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white shadow-xs hover:opacity-90"
                  >
                    <ExternalLink className="size-3.5" />
                    Lihat di Entri Promo
                  </Link>
                  <Link
                    to="/promo/master"
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--status-approved-border)] bg-panel px-3 text-xs font-semibold text-[var(--status-approved-text)] hover:bg-panel/80"
                  >
                    Lihat di Master Promo
                  </Link>
                </>
              )}
            </div>
          </div>
        ))}

      {/* Tabs */}
      <div className="flex items-center gap-1.5 rounded-lg border border-line bg-ink-2 p-1 w-fit">
        <button
          type="button"
          onClick={() => setActiveTab("ALL")}
          className={`rounded-md px-3 py-1.5 text-xs font-medium ${
            activeTab === "ALL"
              ? "bg-panel text-ink-12 shadow-xs"
              : "text-ink-10 hover:text-ink-12"
          }`}
        >
          Semua ({totalRows})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("VALID")}
          className={`rounded-md px-3 py-1.5 text-xs font-medium ${
            activeTab === "VALID"
              ? "bg-panel text-ink-12 shadow-xs"
              : "text-ink-10 hover:text-ink-12"
          }`}
        >
          Valid ({countValid})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("WARNING")}
          className={`rounded-md px-3 py-1.5 text-xs font-medium ${
            activeTab === "WARNING"
              ? "bg-panel text-ink-12 shadow-xs"
              : "text-ink-10 hover:text-ink-12"
          }`}
        >
          Warning ({countWarning})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("ERROR")}
          className={`rounded-md px-3 py-1.5 text-xs font-medium ${
            activeTab === "ERROR"
              ? "bg-panel text-ink-12 shadow-xs"
              : "text-ink-10 hover:text-ink-12"
          }`}
        >
          Error ({countInvalid})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("IGNORED")}
          className={`rounded-md px-3 py-1.5 text-xs font-medium ${
            activeTab === "IGNORED"
              ? "bg-panel text-ink-12 shadow-xs"
              : "text-ink-10 hover:text-ink-12"
          }`}
        >
          Diabaikan ({countIgnored})
        </button>
      </div>

      {(isKwitansiBp || isFcid) && canEditRows && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-panel px-4 py-3 text-xs">
          <div className="font-semibold text-ink-12">
            Atur Pajak Massal ({effectivePpnRate.toLocaleString("id-ID")}% PPN):
          </div>
          <select
            value={bulkPpnType}
            onChange={(e) => setBulkPpnType(e.target.value as PpnType | "")}
            className="h-8 rounded-md border border-line bg-ink-1 px-2.5 text-xs text-ink-12 focus:outline-none"
          >
            <option value="">-- Jenis PPN (Opsional) --</option>
            {ppnTypes.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
          <select
            value={bulkPphRateId}
            onChange={(e) => setBulkPphRateId(e.target.value)}
            className="h-8 rounded-md border border-line bg-ink-1 px-2.5 text-xs text-ink-12 focus:outline-none"
          >
            <option value="">-- Tarif PPh (Opsional) --</option>
            {pphRates.map((rate) => {
              const rateText = `${rate.rate}%`;
              const label = rate.name.includes(rateText)
                ? rate.name
                : `${rate.name} (${rateText})`;
              return (
                <option key={rate.id} value={rate.id}>
                  {label}
                </option>
              );
            })}
          </select>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={bulkTaxApplying || selectedRowIds.length === 0}
            onClick={() => void handleBulkTaxApply("selected")}
            className="h-8 whitespace-nowrap text-xs"
          >
            {bulkTaxApplying
              ? "Menerapkan..."
              : `Terapkan ke Terpilih (${selectedRowIds.length})`}
          </Button>
          <Button
            type="button"
            size="sm"
            disabled={bulkTaxApplying}
            onClick={() => void handleBulkTaxApply("all")}
            className="h-8 whitespace-nowrap text-xs"
          >
            Terapkan ke Semua Baris Aktif
          </Button>
        </div>
      )}

      {/* Staging Data Table */}
      {loadingRows ? (
        <div className="flex h-32 items-center justify-center rounded-xl border border-line bg-panel">
          <Loader2 className="size-6 animate-spin text-ink-8" />
        </div>
      ) : filteredRows.length === 0 ? (
        <div className="rounded-xl border border-line bg-panel p-8 text-center text-sm text-ink-10">
          Tidak ada baris yang cocok dengan filter tab ini.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-line bg-panel shadow-xs">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line bg-ink-2/60 text-ink-10 font-semibold uppercase">
              {isDcvPayment ? (
                <tr>
                  <th className="px-3 py-2.5 w-12 text-center">#</th>
                  <th className="px-3 py-2.5 w-24">Status</th>
                  <th className="px-3 py-2.5">Document No</th>
                  <th className="px-3 py-2.5 w-20">Jenis</th>
                  <th className="px-3 py-2.5 w-28">Tgl</th>
                  <th className="px-3 py-2.5">Rekening</th>
                  <th className="px-3 py-2.5 text-right">Total</th>
                  <th className="px-3 py-2.5 min-w-[230px]">No. Klaim</th>
                  <th className="px-3 py-2.5 text-right">Paid</th>
                  <th className="px-3 py-2.5">Remark</th>
                  <th className="px-3 py-2.5">Catatan Validasi</th>
                  {canEditRows && (
                    <th className="px-3 py-2.5 text-right w-24">Aksi</th>
                  )}
                </tr>
              ) : (
                <tr>
                  {(isKwitansiBp || isFcid) && canEditRows && (
                    <th className="px-2 py-2.5 w-9 text-center">
                      <input
                        type="checkbox"
                        aria-label="Pilih semua baris"
                        checked={
                          filteredRows.some((r) => !r.is_ignored) &&
                          filteredRows
                            .filter((r) => !r.is_ignored)
                            .every((r) => selectedRowIds.includes(r.id))
                        }
                        onChange={(e) => {
                          const selectableIds = filteredRows
                            .filter((r) => !r.is_ignored)
                            .map((r) => r.id);
                          setSelectedRowIds(e.target.checked ? selectableIds : []);
                        }}
                        className="size-3.5 rounded border-line accent-ink-12"
                      />
                    </th>
                  )}
                  <th className="px-3 py-2.5 w-12 text-center">#</th>
                  <th className="px-3 py-2.5 w-24">Status</th>
                  <th className="px-3 py-2.5">
                    {isBr4
                      ? "No CN"
                      : isKwitansiBp
                        ? "Master Promo"
                        : "Kode Promo"}
                  </th>
                  <th className="px-3 py-2.5">
                    {isBr4 ? "Text / Keterangan" : "Nama Promo / Keterangan"}
                  </th>
                  <th className="px-3 py-2.5">
                    {isBr4 ? "Reference" : "Outlet / Entitas"}
                  </th>
                  <th className="px-3 py-2.5">
                    {isKwitansiBp ? "No. BP / Kwitansi" : "No. Dokumen"}
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    {isBr4 ? "Total" : "Nominal / Budget"}
                  </th>
                  {(isKwitansiBp || isFcid) && (
                    <>
                      <th className="px-3 py-2.5 min-w-[215px]">Jenis PPN</th>
                      <th className="px-3 py-2.5 min-w-[180px]">Tarif PPh</th>
                      <th className="px-3 py-2.5 min-w-[235px] text-right">
                        Breakdown (DPP / PPN / PPh)
                      </th>
                    </>
                  )}
                  <th className="px-3 py-2.5">Catatan / Validasi</th>
                  {canEditRows && (
                    <th className="px-3 py-2.5 text-right w-24">Aksi</th>
                  )}
                </tr>
              )}
            </thead>
            <tbody className="divide-y divide-line">
              {filteredRows.map((r) => {
                const parsed = (r.parsed_data || {}) as Record<string, any>;
                const nominal =
                  parsed.total != null
                    ? parsed.total
                    : parsed.nominal != null
                      ? parsed.nominal
                      : parsed.budget_dpp != null
                        ? parsed.budget_dpp
                        : null;

                const isInvalid =
                  r.validation_status === "ERROR" ||
                  (r.validation_status as string) === "INVALID";

                if (isDcvPayment) {
                  const rowClaimOptions: SearchableSelectOption[] =
                    r.resolved_claim_id &&
                    !claimOptions.some(
                      (opt) => opt.value === r.resolved_claim_id,
                    )
                      ? [
                          {
                            value: r.resolved_claim_id,
                            label: String(
                              parsed.matched_no_claim ||
                                parsed.no_claim ||
                                r.resolved_claim_id,
                            ),
                            sublabel: "Klaim terpilih",
                          },
                          ...claimOptions,
                        ]
                      : claimOptions;
                  const jenisBadge = String(parsed.jenis || "CN");
                  const remarkText =
                    parsed.line_remark || parsed.header_remark || "";

                  return (
                    <tr
                      key={r.id}
                      className={`hover:bg-ink-2/30 ${
                        r.is_ignored ? "opacity-50 bg-ink-2/20" : ""
                      }`}
                    >
                      <td className="px-3 py-2.5 text-center font-mono text-ink-10">
                        {r.row_index}
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`inline-flex rounded px-2 py-0.5 text-[10px] font-bold ${
                            r.is_ignored
                              ? "bg-ink-3 text-ink-10"
                              : r.validation_status === "VALID"
                                ? "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]"
                                : r.validation_status === "WARNING"
                                  ? "bg-amber-500/10 text-amber-500"
                                  : "bg-[var(--status-rejected-tint)] text-[var(--status-rejected-text)]"
                          }`}
                        >
                          {r.is_ignored ? "IGNORED" : r.validation_status}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 font-mono font-medium text-ink-12">
                        <div>{parsed.no_cn || "–"}</div>
                        {parsed.cn_number_alias && (
                          <div className="mt-0.5 text-[10px] text-ink-10">
                            Alias: {String(parsed.cn_number_alias)}
                          </div>
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`inline-flex rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                            jenisBadge === "TF"
                              ? "bg-sky-500/10 text-sky-600 dark:text-sky-400"
                              : "bg-ink-3 text-ink-11"
                          }`}
                        >
                          {jenisBadge}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 font-mono text-ink-11 whitespace-nowrap">
                        {parsed.tgl_cn || "–"}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-ink-11">
                        {parsed.transfer_account || "–"}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular font-medium text-ink-12 whitespace-nowrap">
                        {parsed.total_cn != null
                          ? formatRupiah(Number(parsed.total_cn))
                          : "–"}
                      </td>
                      <td className="px-3 py-2.5">
                        {canEditRows && !r.is_ignored ? (
                          <div className="min-w-[220px] space-y-1">
                            <SearchableSelect
                              options={rowClaimOptions}
                              value={r.resolved_claim_id ?? ""}
                              onChange={(val) =>
                                void handleAssignClaim(r, val)
                              }
                              onSearchChange={setClaimSearch}
                              filterLocally={false}
                              allowEmpty
                              emptyLabel="Pilih Klaim..."
                              placeholder="Pilih Klaim..."
                              searchPlaceholder="Cari nomor klaim..."
                              emptyText="Klaim tidak ditemukan."
                              disabled={rowUpdatingId === r.id}
                            />
                            {parsed.no_claim && (
                              <div className="font-mono text-[10px] text-ink-10">
                                Excel: {String(parsed.no_claim)}
                              </div>
                            )}
                          </div>
                        ) : (
                          <span className="font-mono text-ink-12">
                            {parsed.matched_no_claim || parsed.no_claim || "–"}
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular font-medium text-ink-12 whitespace-nowrap">
                        {parsed.nominal_klaim != null
                          ? formatRupiah(Number(parsed.nominal_klaim))
                          : "–"}
                      </td>
                      <td
                        className="px-3 py-2.5 text-ink-11 max-w-[200px] truncate"
                        title={String(remarkText || "")}
                      >
                        {remarkText || "–"}
                      </td>
                      <td className="px-3 py-2.5">
                        {r.validation_message ? (
                          <span
                            className={`text-[11px] ${
                              isInvalid
                                ? "text-[var(--status-rejected-text)]"
                                : "text-amber-500"
                            }`}
                          >
                            {r.validation_message}
                          </span>
                        ) : (
                          <span className="text-[11px] text-[var(--status-approved-text)]">
                            Siap diposting
                          </span>
                        )}
                      </td>
                      {canEditRows && (
                        <td className="px-3 py-2.5 text-right">
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            disabled={rowUpdatingId === r.id}
                            onClick={() => handleToggleIgnore(r)}
                            className="h-6 px-2 text-[11px] whitespace-nowrap"
                          >
                            {r.is_ignored ? "Pakai" : "Abaikan"}
                          </Button>
                        </td>
                      )}
                    </tr>
                  );
                }

                const rowPpnType = (parsed.ppn_type || "PPN_KELUARAN") as PpnType;
                const rowPpnRate =
                  parsed.ppn_rate != null ? Number(parsed.ppn_rate) : effectivePpnRate;
                const rowPphRateId = parsed.pph_rate_id
                  ? String(parsed.pph_rate_id)
                  : defaultPphRateId;
                const rowPphRate =
                  parsed.pph_rate != null
                    ? Number(parsed.pph_rate)
                    : (pphRates.find((p) => p.id === rowPphRateId)?.rate ?? 0);
                const liveTax =
                  parsed.dpp_amount != null
                    ? {
                        dpp: Number(parsed.dpp_amount),
                        ppnIncludedInfo: Number(parsed.ppn_amount ?? 0),
                        pphAmount: Number(parsed.pph_amount ?? 0),
                      }
                    : computeTaxBreakdown(
                        Number(nominal || 0),
                        rowPpnType,
                        rowPpnRate,
                        rowPphRate,
                      );

                return (
                  <tr
                    key={r.id}
                    className={`hover:bg-ink-2/30 ${
                      r.is_ignored ? "opacity-50 bg-ink-2/20" : ""
                    }`}
                  >
                    {(isKwitansiBp || isFcid) && canEditRows && (
                      <td className="px-2 py-2.5 text-center">
                        <input
                          type="checkbox"
                          disabled={r.is_ignored}
                          checked={selectedRowIds.includes(r.id)}
                          onChange={(e) => {
                            setSelectedRowIds((prev) =>
                              e.target.checked
                                ? [...prev, r.id]
                                : prev.filter((id) => id !== r.id),
                            );
                          }}
                          className="size-3.5 rounded border-line accent-ink-12"
                        />
                      </td>
                    )}
                    <td className="px-3 py-2.5 text-center font-mono text-ink-10">
                      {r.row_index}
                    </td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`inline-flex rounded px-2 py-0.5 text-[10px] font-bold ${
                          r.is_ignored
                            ? "bg-ink-3 text-ink-10"
                            : r.validation_status === "VALID"
                              ? "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]"
                              : r.validation_status === "WARNING"
                                ? "bg-amber-500/10 text-amber-500"
                                : "bg-[var(--status-rejected-tint)] text-[var(--status-rejected-text)]"
                        }`}
                      >
                        {r.is_ignored ? "IGNORED" : r.validation_status}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 font-mono font-medium text-ink-12">
                      {isKwitansiBp && canEditRows && !r.is_ignored ? (
                        <div className="min-w-[220px] space-y-1">
                          <SearchableSelect
                            options={masterPromoOptions}
                            value={r.resolved_promo_id ?? ""}
                            onChange={(val) =>
                              void handleAssignMasterPromo(r, val)
                            }
                            allowEmpty
                            emptyLabel={
                              parsed.no_bp || parsed.kode_promo
                                ? `Auto-create (${String(parsed.no_bp || parsed.kode_promo)})`
                                : "Pilih Master Promo..."
                            }
                            placeholder={
                              parsed.no_bp || parsed.kode_promo
                                ? `Auto-create (${String(parsed.no_bp || parsed.kode_promo)})`
                                : "Pilih Master Promo..."
                            }
                            searchPlaceholder="Cari kode / nama promo..."
                            emptyText="Master Promo tidak ditemukan."
                            disabled={rowUpdatingId === r.id}
                          />
                          {!r.resolved_promo_id && parsed.will_auto_create_promo && (
                            <div className="inline-flex items-center rounded border border-sky-300/60 bg-sky-500/10 px-1.5 py-0.5 text-[10px] font-medium text-sky-700 dark:text-sky-300">
                              Auto-create Master:{" "}
                              {String(parsed.no_bp || parsed.kode_promo)}
                            </div>
                          )}
                        </div>
                      ) : isKwitansiBp ? (
                        <div className="space-y-1">
                          <div>
                            {parsed.matched_kode_promo ||
                              parsed.kode_promo ||
                              parsed.no_bp ||
                              "–"}
                          </div>
                          {!r.resolved_promo_id && parsed.will_auto_create_promo && (
                            <div className="inline-flex items-center rounded border border-sky-300/60 bg-sky-500/10 px-1.5 py-0.5 text-[10px] font-medium text-sky-700 dark:text-sky-300">
                              Auto-create Master:{" "}
                              {String(parsed.no_bp || parsed.kode_promo)}
                            </div>
                          )}
                        </div>
                      ) : (
                        (isBr4
                          ? parsed.no_cn
                          : parsed.kode_promo) || "–"
                      )}
                    </td>
                    <td
                      className="px-3 py-2.5 text-ink-12 max-w-[220px]"
                      title={isBr4 ? parsed.text : parsed.nama_promo}
                    >
                      <div className="truncate">
                        {(isBr4 ? parsed.text : parsed.nama_promo) || "–"}
                      </div>
                      {isKwitansiBp && (
                        <div className="mt-0.5 flex flex-wrap gap-1.5 text-[10px] text-ink-10">
                          {parsed.periode_month && (
                            <span>Periode: {parsed.periode_month}</span>
                          )}
                          {Number(parsed.excel_pph_amount || 0) > 0 && (
                            <span>
                              PPh Excel: Rp{" "}
                              {Number(parsed.excel_pph_amount).toLocaleString(
                                "id-ID",
                              )}
                            </span>
                          )}
                          {Number(parsed.nominal_adj || 0) !== 0 && (
                            <span>
                              Adj: Rp{" "}
                              {Number(parsed.nominal_adj).toLocaleString(
                                "id-ID",
                              )}
                            </span>
                          )}
                        </div>
                      )}
                      {isFcid && (
                        <div className="mt-0.5 flex flex-wrap gap-1.5 text-[10px] text-ink-10">
                          {parsed.jenis_promo && (
                            <span>{String(parsed.jenis_promo).replaceAll("_", " ")}</span>
                          )}
                          {parsed.budget_source_column && (
                            <span>
                              Sumber: {String(parsed.budget_source_column)} (DPP)
                            </span>
                          )}
                        </div>
                      )}
                    </td>
                    <td
                      className="px-3 py-2.5 text-ink-11 max-w-[150px] truncate"
                      title={isBr4 ? parsed.reference : parsed.outlet_name}
                    >
                      {(isBr4 ? parsed.reference : parsed.outlet_name) || "–"}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-ink-11">
                      {isBr4 ? (
                        parsed.document_number || "–"
                      ) : isKwitansiBp ? (
                        <div>
                          <div>{parsed.no_bp || parsed.no_dokumen || "–"}</div>
                          {parsed.no_dokumen &&
                            parsed.no_bp &&
                            parsed.no_dokumen !== parsed.no_bp && (
                              <div className="text-[10px] text-ink-9">
                                Kwitansi: {String(parsed.no_dokumen)}
                              </div>
                            )}
                        </div>
                      ) : (
                        parsed.no_dokumen || "–"
                      )}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular font-medium text-ink-12">
                      {nominal != null
                        ? `Rp ${Number(nominal).toLocaleString("id-ID")}`
                        : "–"}
                    </td>
                    {(isKwitansiBp || isFcid) && (
                      <>
                        <td className="px-3 py-2.5">
                          {canEditRows && !r.is_ignored ? (
                            <select
                              value={rowPpnType}
                              disabled={rowUpdatingId === r.id}
                              onChange={(e) =>
                                void handleUpdateRowTax(r, {
                                  ppn_type: e.target.value as PpnType,
                                })
                              }
                              className="h-7 w-full rounded border border-line bg-ink-1 px-1.5 text-[11px] text-ink-12"
                            >
                              {ppnTypes.map((opt) => (
                                <option key={opt.value} value={opt.value}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                          ) : (
                            <span className="text-[11px] text-ink-11">
                              {PPN_TYPE_LABEL[rowPpnType] || rowPpnType}
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2.5">
                          {canEditRows && !r.is_ignored ? (
                            <select
                              value={rowPphRateId}
                              disabled={rowUpdatingId === r.id}
                              onChange={(e) =>
                                void handleUpdateRowTax(r, {
                                  pph_rate_id: e.target.value || null,
                                })
                              }
                              className="h-7 w-full rounded border border-line bg-ink-1 px-1.5 text-[11px] text-ink-12"
                            >
                              {pphRates.length === 0 ? (
                                <option value="">Tanpa PPh (0%)</option>
                              ) : (
                                pphRates.map((rate) => {
                                  const rateText = `${rate.rate}%`;
                                  const label = rate.name.includes(rateText)
                                    ? rate.name
                                    : `${rate.name} (${rateText})`;
                                  return (
                                    <option key={rate.id} value={rate.id}>
                                      {label}
                                    </option>
                                  );
                                })
                              )}
                            </select>
                          ) : (
                            <span className="text-[11px] text-ink-11">
                              {rowPphRate > 0 ? `${rowPphRate}%` : "0%"}
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-right tabular text-[11px] text-ink-11 whitespace-nowrap">
                          {nominal != null && Number(nominal) > 0 ? (
                            <div className="space-y-0.5">
                              <div className="font-medium text-ink-12">
                                DPP: {formatRupiah(liveTax.dpp)}
                              </div>
                              <div>
                                PPN ({rowPpnType === "TANPA_PPN" ? 0 : rowPpnRate}%):{" "}
                                {formatRupiah(liveTax.ppnIncludedInfo)} | PPh:{" "}
                                {formatRupiah(liveTax.pphAmount)}
                              </div>
                            </div>
                          ) : (
                            "–"
                          )}
                        </td>
                      </>
                    )}
                    <td className="px-3 py-2.5">
                      {r.validation_message ? (
                        <span
                          className={`text-[11px] ${
                            isInvalid
                              ? "text-[var(--status-rejected-text)]"
                              : "text-amber-500"
                          }`}
                        >
                          {r.validation_message}
                        </span>
                      ) : (
                        <span className="text-[11px] text-[var(--status-approved-text)]">
                          Siap diposting
                        </span>
                      )}
                    </td>
                    {canEditRows && (
                      <td className="px-3 py-2.5 text-right">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={rowUpdatingId === r.id}
                          onClick={() => handleToggleIgnore(r)}
                          className="h-6 px-2 text-[11px]"
                        >
                          {r.is_ignored ? "Pakai" : "Abaikan"}
                        </Button>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>

          {/* Pagination Toolbar */}
          <div className="flex flex-col gap-3 border-t border-line bg-ink-1/40 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="text-xs text-ink-10">
              Menampilkan{" "}
              <span className="font-semibold text-ink-12">
                {totalRows === 0 ? 0 : (page - 1) * pageSize + 1}
              </span>{" "}
              sampai{" "}
              <span className="font-semibold text-ink-12">
                {Math.min(page * pageSize, totalRows)}
              </span>{" "}
              dari{" "}
              <span className="font-semibold text-ink-12">{totalRows}</span>{" "}
              baris
            </div>

            <div className="flex items-center gap-2">
              <div className="flex items-center gap-1.5 text-xs text-ink-10 mr-2">
                <span>Baris per halaman:</span>
                <select
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setPage(1);
                  }}
                  className="h-7 rounded border border-line bg-panel px-1.5 text-xs text-ink-12 focus:outline-hidden"
                >
                  <option value={25}>25</option>
                  <option value={50}>50</option>
                  <option value={100}>100</option>
                  <option value={200}>200</option>
                </select>
              </div>

              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="h-7 px-2 text-xs"
              >
                <ChevronLeft className="size-3.5 mr-1" />
                Sebelumnya
              </Button>
              <span className="px-2 text-xs text-ink-11 font-mono">
                {page} / {meta.total_pages || 1}
              </span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={page >= (meta.total_pages || 1)}
                onClick={() =>
                  setPage((p) => Math.min(meta.total_pages || 1, p + 1))
                }
                className="h-7 px-2 text-xs"
              >
                Berikutnya
                <ChevronRight className="size-3.5 ml-1" />
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Modal Konfirmasi Posting */}
      <SettleModal
        open={confirmPostOpen}
        onClose={() => {
          if (!posting) {
            setConfirmPostOpen(false);
            setDcvMismatchMsg(null);
            setDcvUseSumAlokasi(false);
            setFr66ConfirmMsg(null);
            setFr66Warnings([]);
          }
        }}
        title={
          isZeroPosted
            ? "Konfirmasi Posting Ulang ke Database"
            : "Konfirmasi Posting ke Database"
        }
        description={
          isZeroPosted
            ? "Data pada batch ini belum tersimpan sebelumnya. Jalankan posting ulang sekarang?"
            : "Semua baris data yang valid akan langsung diposting ke sistem promo dan claim."
        }
        size="md"
        footer={
          <div className="flex w-full items-center justify-between">
            <Button
              type="button"
              variant="outline"
              disabled={posting}
              onClick={() => {
                setConfirmPostOpen(false);
                setDcvMismatchMsg(null);
                setDcvUseSumAlokasi(false);
                setFr66ConfirmMsg(null);
                setFr66Warnings([]);
              }}
            >
              Batal
            </Button>
            <Button
              type="button"
              variant="default"
              disabled={posting}
              onClick={() => void handlePostBatch({ withOverride: false })}
              className="whitespace-nowrap"
            >
              {posting ? (
                <>
                  <Loader2 className="mr-1.5 size-4 animate-spin" />
                  Memposting...
                </>
              ) : (
                <>
                  <Send className="mr-1.5 size-4" />
                  {isZeroPosted
                    ? "Ya, Posting Ulang Sekarang"
                    : "Ya, Posting Sekarang"}
                </>
              )}
            </Button>
          </div>
        }
      >
        <div className="space-y-3 py-2 text-xs text-ink-11 leading-relaxed">
          <p>
            Tindakan ini akan memposting{" "}
            <strong>
              {isBr4 || isKwitansiBp || isFcid || isDcvPayment
                ? countValid + countWarning
                : countValid}
            </strong>{" "}
            baris data ke dalam sistem secara atomik (jika satu error, seluruh
            batch di-rollback).
          </p>
          <div className="rounded-lg border border-line bg-ink-2 p-3 space-y-1.5">
            <div className="flex justify-between">
              <span>Profil Dokumen:</span>
              <strong className="text-ink-12">{profileName}</strong>
            </div>
            <div className="flex justify-between">
              <span>Nama File:</span>
              <span className="font-mono text-ink-12">{batch.filename}</span>
            </div>
            <div className="flex justify-between">
              <span>Jumlah Baris Diposting:</span>
              <strong className="text-[var(--status-approved-text)]">
                {isBr4 || isKwitansiBp || isFcid || isDcvPayment
                  ? countValid + countWarning
                  : countValid}{" "}
                baris
              </strong>
            </div>
            {countInvalid > 0 && (
              <div className="flex justify-between text-[var(--status-rejected-text)]">
                <span>Baris Gagal (dilewati):</span>
                <strong>{countInvalid} baris</strong>
              </div>
            )}
          </div>

          {actionError && !dcvMismatchMsg && !br4ShortageMsg && !fr66ConfirmMsg && (
            <div className="flex items-start gap-2 rounded-lg border border-[var(--status-rejected-border)] bg-[var(--status-rejected-tint)] p-3 text-xs text-[var(--status-rejected-text)]">
              <AlertCircle className="mt-0.5 size-4 shrink-0" />
              <span>{actionError}</span>
            </div>
          )}

          {fr66ConfirmMsg && (
            <div className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
              <div className="font-semibold">
                Peringatan Batas Tagihan Claim
              </div>
              <p>{fr66ConfirmMsg}</p>
              {fr66Warnings.length > 0 && (
                <ul className="list-disc pl-4 space-y-0.5 text-[11px]">
                  {fr66Warnings.map((w, idx) => (
                    <li key={idx}>
                      Claim <strong>{w.no_claim}</strong>: batas{" "}
                      {formatRupiah(w.ceiling)}, total alokasi akan menjadi{" "}
                      {formatRupiah(w.projected_total)} (lebih{" "}
                      {formatRupiah(w.excess_amount)}).
                    </li>
                  ))}
                </ul>
              )}
              <Button
                type="button"
                size="sm"
                disabled={posting}
                onClick={() => void handlePostBatch({ confirmOverClaim: true })}
                className="bg-amber-600 text-white hover:bg-amber-700 whitespace-nowrap"
              >
                Konfirmasi Over-Claim &amp; Posting
              </Button>
            </div>
          )}

          {dcvMismatchMsg && isDcvPayment && (
            <div className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
              <div className="font-semibold">
                Selisih Amount Paid &amp; Total Paid (Σ Paid)
              </div>
              <p>{dcvMismatchMsg}</p>
              <Button
                type="button"
                size="sm"
                disabled={posting}
                onClick={() => void handlePostBatch({ useSumAlokasi: true })}
                className="bg-amber-600 text-white hover:bg-amber-700 whitespace-nowrap"
              >
                Gunakan Total Paid (Σ Paid) sebagai Total CN
              </Button>
            </div>
          )}

          {batch.existing_promo_warning && !isBr4 && !isDcvPayment && (
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200 space-y-1">
              <div className="font-semibold">
                Peringatan: Kode Promo Sudah Ada di Master Promo
              </div>
              <p>
                Kode <strong>{batch.existing_promo_warning.kode_promo}</strong>{" "}
                ({batch.existing_promo_warning.nama_promo}) sudah terdaftar
                dengan{" "}
                <strong>{batch.existing_promo_warning.entri_count}</strong>{" "}
                entri aktif.
              </p>
              {!batch.existing_promo_warning.allow_multi_entri ? (
                <p className="text-[11px] font-medium text-red-700 dark:text-red-300">
                  Program ini saat ini tidak mengizinkan Multi-Entri. Hubungi
                  Admin untuk mengaktifkannya di halaman Master Promo jika
                  memang pembayaran bertahap.
                </p>
              ) : (
                <p className="text-[11px]">
                  Tekan Ya, Posting Sekarang hanya jika baris impor ini memang
                  ditujukan ke program tersebut.
                </p>
              )}
            </div>
          )}

          {br4ShortageMsg && isBr4 && (
            <div className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
              <div className="font-semibold">Saldo CN Tidak Cukup (BR4)</div>
              <p>{br4ShortageMsg}</p>
              {br4Shortages.length > 0 && (
                <ul className="list-disc pl-4 space-y-0.5 text-[11px]">
                  {br4Shortages.map((s, idx) => (
                    <li key={idx}>
                      CN <strong>{s.no_cn}</strong>: sisa Rp{" "}
                      {s.remaining.toLocaleString("id-ID")}, dibutuhkan Rp{" "}
                      {s.requested.toLocaleString("id-ID")} (kurang Rp{" "}
                      {s.shortage.toLocaleString("id-ID")})
                    </li>
                  ))}
                </ul>
              )}
              {isAdminUser ? (
                <div className="space-y-2 border-t border-amber-200 pt-2 dark:border-amber-800">
                  <label className="block font-medium">
                    Alasan Override Admin (min. 5 karakter)
                  </label>
                  <input
                    type="text"
                    value={overrideReason}
                    onChange={(e) => setOverrideReason(e.target.value)}
                    placeholder="cth: Koreksi mutasi GL BR4 sesuai rekening koran"
                    className="w-full rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 text-xs text-neutral-900 dark:border-amber-700 dark:bg-neutral-900 dark:text-neutral-100"
                  />
                  <Button
                    type="button"
                    size="sm"
                    disabled={posting || overrideReason.trim().length < 5}
                    onClick={() => void handlePostBatch({ withOverride: true })}
                    className="bg-amber-600 text-white hover:bg-amber-700 whitespace-nowrap"
                  >
                    Post dengan Override Admin
                  </Button>
                </div>
              ) : (
                <p className="text-[11px]">
                  Silakan edit / abaikan (ignore) baris yang melebihi saldo,
                  atau hubungi Admin untuk override mutasi BR4.
                </p>
              )}
            </div>
          )}
          <p className="text-ink-10">
            Setelah diposting, status batch akan menjadi <strong>POSTED</strong>{" "}
            dan data akan tersimpan di{" "}
            <strong>
              {isDcvPayment
                ? "Pembayaran Klaim (/pembayaran/cn atau /pembayaran/tf)"
                : batch.file_type === "PROMO_FCID" ||
                    batch.file_type === "PROMO_BP" ||
                    batch.file_type === "FCID_MONITORING"
                  ? "Master Promo (/promo/master)"
                  : "Entri Promo (/promo/entri) & Master Promo"}
            </strong>
            .
          </p>
        </div>
      </SettleModal>

      <SettleModal
        open={rejectOpen}
        onClose={() => {
          if (!rejecting) {
            setRejectOpen(false);
            setRejectError(null);
          }
        }}
        title="Tolak Batch Monitoring FCID"
        description="Alasan penolakan minimal 10 karakter dan akan tersimpan pada batch."
        size="md"
        footer={
          <div className="flex w-full items-center justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={rejecting}
              onClick={() => {
                setRejectOpen(false);
                setRejectError(null);
              }}
            >
              Batal
            </Button>
            <Button
              type="button"
              variant="destructive"
              disabled={rejecting}
              onClick={() => void handleRejectBatch()}
              className="whitespace-nowrap"
            >
              {rejecting ? (
                <Loader2 className="mr-1.5 size-4 animate-spin" />
              ) : (
                <X className="mr-1.5 size-4" />
              )}
              {rejecting ? "Menolak..." : "Kirim Penolakan"}
            </Button>
          </div>
        }
      >
        <div className="space-y-2">
          <FormLabel required>Alasan Penolakan</FormLabel>
          <Textarea
            value={rejectReason}
            onChange={(e) => {
              setRejectReason(e.target.value);
              if (rejectError) setRejectError(null);
            }}
            rows={4}
            placeholder="Contoh: Budget program belum sesuai dengan kesepakatan principal."
            error={Boolean(rejectError)}
          />
          {rejectError && (
            <p className="text-xs font-medium text-rose-600">{rejectError}</p>
          )}
        </div>
      </SettleModal>
    </div>
  );
}
