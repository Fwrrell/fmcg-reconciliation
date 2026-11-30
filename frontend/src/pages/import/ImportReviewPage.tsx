import { useState } from "react";
import { useParams, Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileCheck2,
  Loader2,
  Send,
} from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { SettleModal } from "@/components/easyui/settle-modal";
import {
  getImportBatch,
  listImportBatchRows,
  updateImportRow,
  postImportBatch,
  cancelImportBatch,
  type ImportBatchDetail,
  type ImportRowItem,
} from "@/services/promo";

export default function ImportReviewPage() {
  const { batchId } = useParams<{ batchId: string }>();

  const [activeTab, setActiveTab] = useState<
    "ALL" | "VALID" | "WARNING" | "ERROR" | "IGNORED"
  >("ALL");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [posting, setPosting] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [confirmPostOpen, setConfirmPostOpen] = useState(false);
  const [rowUpdatingId, setRowUpdatingId] = useState<string | null>(null);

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
        err?.response?.data?.message || "Gagal mengubah status baris."
      );
    } finally {
      setRowUpdatingId(null);
    }
  };

  const handlePostBatch = async () => {
    if (!batchId) return;
    setPosting(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      const res = await postImportBatch(batchId);
      if (res.created_usages && res.created_usages > 0) {
        setActionSuccess(
          "Sukses! Batch BR4 berhasil diposting menjadi 1 dokumen CN Terpakai.",
        );
      } else {
        setActionSuccess(
          `Sukses! Batch berhasil diposting (${res.created_promos} master promo, ${res.created_entries} entri promo berhasil disimpan).`,
        );
      }
      setConfirmPostOpen(false);
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      setActionError(
        err?.response?.data?.message ||
          err?.response?.data?.error?.message ||
          "Gagal memposting data impor ke sistem."
      );
    } finally {
      setPosting(false);
    }
  };

  const handleCancelBatch = async () => {
    if (!batchId) return;
    if (!window.confirm("Batalkan batch impor ini? Seluruh data staging akan dibatalkan.")) {
      return;
    }
    setCancelling(true);
    setActionError(null);
    try {
      await cancelImportBatch(batchId);
      await Promise.all([refetchBatch(), refetchRows()]);
    } catch (err: any) {
      setActionError(
        err?.response?.data?.message || "Gagal membatalkan batch impor."
      );
    } finally {
      setCancelling(false);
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
  const isPosted = batch.status === "POSTED";
  const createdPromos = (batch.summary as any)?.created_promos ?? 0;
  const createdEntries = (batch.summary as any)?.created_entries ?? 0;
  const createdUsages = (batch.summary as any)?.created_usages ?? 0;
  const createdUsageId = (batch.summary as any)?.usage_id as string | undefined;
  const isZeroPosted =
    isPosted && createdPromos === 0 && createdEntries === 0 && createdUsages === 0;
  const canEditRows = isStaged || isZeroPosted;

  const profileName =
    batch.file_type === "CN_BR4"
      ? "Mutasi GL BR4 (CN Terpakai)"
      : batch.file_type === "FCID_MONITORING" || batch.file_type === "PROMO_FCID"
      ? "Monitoring FCID"
      : batch.file_type === "VERMIS_GT" || batch.file_type === "PROMO_VERMIS"
      ? "Vermis GT"
      : batch.file_type === "RETUR_DIGITAL" || batch.file_type === "NOTA_RETUR"
      ? "Nota Retur / Removal"
      : batch.file_type || (batch as any).source_profile || "Dokumen";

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
        title={`Review Staging Impor: ${profileName}`}
        description={`File: ${batch.filename} · Waktu: ${new Date(batch.created_at).toLocaleString("id-ID")}`}
        actions={
          <div className="flex items-center gap-2">
            <Link
              to="/import"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-panel px-3 text-sm text-ink-11 hover:text-ink-12"
            >
              <ArrowLeft className="size-4" />
              Ke Daftar Impor
            </Link>
            {isStaged && (
              <>
                <Button
                  type="button"
                  variant="outline"
                  onClick={handleCancelBatch}
                  disabled={cancelling || posting}
                  className="text-xs text-[var(--status-rejected-text)]"
                >
                  {cancelling ? "Membatalkan..." : "Batalkan Batch"}
                </Button>
                <Button
                  type="button"
                  variant="default"
                  onClick={() => setConfirmPostOpen(true)}
                  disabled={
                    (isBr4 ? countValid + countWarning === 0 : countValid === 0) ||
                    posting
                  }
                >
                  <FileCheck2 className="mr-1.5 size-4" />
                  Posting ke Sistem (
                  {isBr4 ? countValid + countWarning : countValid} Baris)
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
        <div className="flex items-center gap-2 rounded-lg border border-[var(--status-rejected-border)] bg-[var(--status-rejected-tint)] p-3 text-xs text-[var(--status-rejected-text)]">
          <AlertCircle className="size-4 shrink-0" />
          <span>{actionError}</span>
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
                to={createdUsageId ? `/cn-terpakai/${createdUsageId}` : "/cn-terpakai"}
                className="inline-flex h-7 items-center gap-1 rounded bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white shadow-xs hover:opacity-90"
              >
                <ExternalLink className="size-3.5" />
                Buka Dokumen CN Terpakai
              </Link>
            )}
            {(batch.file_type === "PROMO_FCID" || batch.file_type === "PROMO_BP" || batch.file_type === "FCID_MONITORING") && (
              <Link
                to="/promo/master"
                className="inline-flex h-7 items-center gap-1 rounded bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white shadow-xs hover:opacity-90"
              >
                <ExternalLink className="size-3.5" />
                Buka Master Promo
              </Link>
            )}
            {(batch.file_type === "PROMO_VERMIS" || batch.file_type === "VERMIS_GT" || batch.file_type === "NOTA_RETUR" || batch.file_type === "RETUR_DIGITAL") && (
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

      {/* Summary Cards */}
      <div className="grid gap-3 sm:grid-cols-5">
        <div className="rounded-xl border border-line bg-panel p-4">
          <span className="text-xs text-ink-10">Total Baris</span>
          <p className="mt-1 text-2xl font-semibold tabular text-ink-12">
            {totalRows}
          </p>
        </div>
        <div className="rounded-xl border border-[var(--status-approved-border)]/50 bg-[var(--status-approved-tint)]/30 p-4">
          <span className="text-xs text-[var(--status-approved-text)]">Siap Diposting (Valid)</span>
          <p className="mt-1 text-2xl font-semibold tabular text-[var(--status-approved-text)]">
            {countValid}
          </p>
        </div>
        <div className="rounded-xl border border-amber-300/40 bg-amber-500/10 p-4">
          <span className="text-xs text-amber-500">Peringatan (Warning)</span>
          <p className="mt-1 text-2xl font-semibold tabular text-amber-500">
            {countWarning}
          </p>
        </div>
        <div className="rounded-xl border border-[var(--status-rejected-border)]/50 bg-[var(--status-rejected-tint)]/30 p-4">
          <span className="text-xs text-[var(--status-rejected-text)]">Gagal Validasi (Error)</span>
          <p className="mt-1 text-2xl font-semibold tabular text-[var(--status-rejected-text)]">
            {countInvalid}
          </p>
        </div>
        <div className="rounded-xl border border-line bg-ink-2/40 p-4">
          <span className="text-xs text-ink-10">Diabaikan (Ignored)</span>
          <p className="mt-1 text-2xl font-semibold tabular text-ink-10">
            {countIgnored}
          </p>
        </div>
      </div>

      {isPosted && (
        isZeroPosted ? (
          <div className="flex flex-col gap-3 rounded-xl border border-amber-300/60 bg-amber-500/10 p-4 text-xs text-amber-700 dark:text-amber-400 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-2">
              <AlertCircle className="size-4 shrink-0 text-amber-500" />
              <div>
                <span className="font-semibold">Perhatian (Batch Belum Masuk): </span>
                Batch ini berstatus POSTED namun belum ada master promo maupun entri promo yang tersimpan (0 master promo, 0 entri). Klik tombol di kanan untuk memposting ulang ke database.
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
              Semua entri valid dalam batch ini telah resmi tersimpan dalam database promo & klaim ({createdPromos} master promo, {createdEntries} entri).
            </div>
            <div className="flex items-center gap-2">
              {isBr4 && (
              <Link
                to={createdUsageId ? `/cn-terpakai/${createdUsageId}` : "/cn-terpakai"}
                className="inline-flex h-7 items-center gap-1 rounded bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white shadow-xs hover:opacity-90"
              >
                <ExternalLink className="size-3.5" />
                Buka Dokumen CN Terpakai
              </Link>
            )}
            {(batch.file_type === "PROMO_FCID" || batch.file_type === "PROMO_BP" || batch.file_type === "FCID_MONITORING") && (
                <Link
                  to="/promo/master"
                  className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[var(--status-approved-text)] px-3 text-xs font-semibold text-white shadow-xs hover:opacity-90"
                >
                  <ExternalLink className="size-3.5" />
                  Lihat di Master Promo
                </Link>
              )}
              {(batch.file_type === "PROMO_VERMIS" || batch.file_type === "VERMIS_GT" || batch.file_type === "NOTA_RETUR" || batch.file_type === "RETUR_DIGITAL") && (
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
        )
      )}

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
              <tr>
                <th className="px-3 py-2.5 w-12 text-center">#</th>
                <th className="px-3 py-2.5 w-24">Status</th>
                <th className="px-3 py-2.5">{isBr4 ? "No CN" : "Kode Promo"}</th>
                <th className="px-3 py-2.5">{isBr4 ? "Text / Keterangan" : "Nama Promo / Keterangan"}</th>
                <th className="px-3 py-2.5">{isBr4 ? "Reference" : "Outlet / Entitas"}</th>
                <th className="px-3 py-2.5">No. Dokumen</th>
                <th className="px-3 py-2.5 text-right">{isBr4 ? "Total" : "Nominal / Budget"}</th>
                <th className="px-3 py-2.5">Catatan / Validasi</th>
                {canEditRows && <th className="px-3 py-2.5 text-right w-24">Aksi</th>}
              </tr>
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

                const isInvalid = r.validation_status === "ERROR" || (r.validation_status as string) === "INVALID";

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
                      {(isBr4 ? parsed.no_cn : parsed.kode_promo) || "–"}
                    </td>
                    <td className="px-3 py-2.5 text-ink-12 max-w-[200px] truncate" title={isBr4 ? parsed.text : parsed.nama_promo}>
                      {(isBr4 ? parsed.text : parsed.nama_promo) || "–"}
                    </td>
                    <td className="px-3 py-2.5 text-ink-11 max-w-[150px] truncate" title={isBr4 ? parsed.reference : parsed.outlet_name}>
                      {(isBr4 ? parsed.reference : parsed.outlet_name) || "–"}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-ink-11">
                      {(isBr4 ? parsed.document_number : parsed.no_dokumen) || "–"}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular font-medium text-ink-12">
                      {nominal != null
                        ? `Rp ${Number(nominal).toLocaleString("id-ID")}`
                        : "–"}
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
              <span className="font-semibold text-ink-12">{totalRows}</span> baris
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
                onClick={() => setPage((p) => Math.min(meta.total_pages || 1, p + 1))}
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
          if (!posting) setConfirmPostOpen(false);
        }}
        title={isZeroPosted ? "Konfirmasi Posting Ulang ke Database" : "Konfirmasi Posting ke Database"}
        description={
          isZeroPosted
            ? "Batch ini sebelumnya belum tersimpan ke promo. Menjalankan posting ulang sekarang."
            : "Semua baris berstatus VALID akan diposting secara atomik ke database promo & klaim."
        }
        size="md"
        footer={
          <div className="flex w-full items-center justify-between">
            <Button
              type="button"
              variant="outline"
              disabled={posting}
              onClick={() => setConfirmPostOpen(false)}
            >
              Batal
            </Button>
            <Button
              type="button"
              variant="default"
              disabled={posting}
              onClick={handlePostBatch}
            >
              {posting ? (
                <>
                  <Loader2 className="mr-1.5 size-4 animate-spin" />
                  Memposting...
                </>
              ) : (
                <>
                  <Send className="mr-1.5 size-4" />
                  {isZeroPosted ? "Ya, Posting Ulang Sekarang" : "Ya, Posting Sekarang"}
                </>
              )}
            </Button>
          </div>
        }
      >
        <div className="space-y-3 py-2 text-xs text-ink-11 leading-relaxed">
          <p>
            Tindakan ini akan memposting <strong>{countValid}</strong> baris data ke dalam sistem secara atomik (jika satu error, seluruh batch di-rollback).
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
              <strong className="text-[var(--status-approved-text)]">{countValid} baris</strong>
            </div>
            {countInvalid > 0 && (
              <div className="flex justify-between text-[var(--status-rejected-text)]">
                <span>Baris Gagal (dilewati):</span>
                <strong>{countInvalid} baris</strong>
              </div>
            )}
          </div>
          <p className="text-ink-10">
            Setelah diposting, status batch akan menjadi <strong>POSTED</strong> dan data akan tersimpan di{" "}
            <strong>
              {batch.file_type === "PROMO_FCID" || batch.file_type === "PROMO_BP" || batch.file_type === "FCID_MONITORING"
                ? "Master Promo (/promo/master)"
                : "Entri Promo (/promo/entri) & Master Promo"}
            </strong>.
          </p>
        </div>
      </SettleModal>
    </div>
  );
}
