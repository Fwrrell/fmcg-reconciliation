import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Check, RefreshCw, Search, X } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Skeleton } from "@/components/easyui/skeleton";
import { Button } from "@/components/ui/button";
import { FormLabel, Input, Textarea } from "@/components/ui/form";
import { PPN_TYPE_LABEL, PPN_TYPE_OPTIONS, computeTaxBreakdown, formatRupiah } from "@/lib/promo";
import { getTaxOptions, type PphRateItem, type TaxOptionPpnType } from "@/services/admin";
import type { PpnType } from "@/types/promo";
import {
  approveImportBatch,
  approvePromoEntry,
  getApiErrorMessage,
  listImportBatches,
  listPromoEntries,
  rejectImportBatch,
  rejectPromoEntry,
  type ImportBatchItem,
  type PromoEntryList,
  type PromoEntryRow,
} from "@/services/promo";
import { useAuthStore } from "@/store/useAuthStore";

type ApprovalTab = "ENTRI" | "FCID";

export default function ApprovalPage() {
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";
  const user = useAuthStore((state) => state.user);

  const [tab, setTab] = useState<ApprovalTab>("ENTRI");
  const [list, setList] = useState<PromoEntryList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [reasonError, setReasonError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [keyword, setKeyword] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState<PromoEntryRow | null>(null);
  const [reason, setReason] = useState("");
  const [batches, setBatches] = useState<ImportBatchItem[]>([]);
  const [batchLoading, setBatchLoading] = useState(false);
  const [batchError, setBatchError] = useState<string | null>(null);
  const [batchBusyId, setBatchBusyId] = useState<string | null>(null);
  const [rejectingBatch, setRejectingBatch] =
    useState<ImportBatchItem | null>(null);
  const [batchReason, setBatchReason] = useState("");
  const [batchReasonError, setBatchReasonError] = useState<string | null>(null);
  const [pphRates, setPphRates] = useState<PphRateItem[]>([]);
  const [ppnTypes, setPpnTypes] = useState<TaxOptionPpnType[]>(
    PPN_TYPE_OPTIONS.map((o) => ({
      value: o.value,
      label: o.label,
      is_ppn_included: o.value === "PPN_MASUKAN" || o.value === "PPN_DIRECT",
    })),
  );
  const [effectivePpnRate, setEffectivePpnRate] = useState<number>(11);
  const [taxDrafts, setTaxDrafts] = useState<
    Record<string, { ppnType: PpnType | ""; pphRateId: string }>
  >({});

  useEffect(() => {
    if (!divisionId) return;
    let cancelled = false;
    void getTaxOptions(divisionId)
      .then((opts) => {
        if (cancelled) return;
        setPphRates(opts.pph_rates);
        if (opts.ppn_types?.length) {
          setPpnTypes(opts.ppn_types);
        }
        setEffectivePpnRate(opts.effective_ppn_rate);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [divisionId]);

  useEffect(() => {
    const timer = window.setTimeout(() => setKeyword(search.trim()), 350);
    return () => window.clearTimeout(timer);
  }, [search]);

  const load = useCallback(async () => {
    if (!divisionId) return;
    setLoading(true);
    setError(null);
    try {
      setList(await listPromoEntries({ divisionId, status: "SUBMITTED", q: keyword, page: 1, size: 50 }));
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal memuat antrian approval."));
    } finally {
      setLoading(false);
    }
  }, [divisionId, keyword]);

  const loadBatches = useCallback(async () => {
    if (!divisionId) return;
    setBatchLoading(true);
    setBatchError(null);
    try {
      setBatches(
        await listImportBatches(divisionId, {
          status: "PENDING_APPROVAL",
          q: keyword || undefined,
        }),
      );
    } catch (err) {
      setBatchError(getApiErrorMessage(err, "Gagal memuat antrean batch."));
    } finally {
      setBatchLoading(false);
    }
  }, [divisionId, keyword]);

  useEffect(() => {
    if (tab === "ENTRI") {
      void load();
    } else {
      void loadBatches();
    }
  }, [tab, load, loadBatches]);

  const defaultPphId =
    pphRates.find((r) => r.is_default)?.id ?? pphRates[0]?.id ?? "";

  const getRowTax = useCallback(
    (row: PromoEntryRow) => {
      const override = taxDrafts[row.id];
      return {
        ppnType: (override ? override.ppnType : (row.ppn_type ?? "")) as PpnType | "",
        pphRateId: override ? override.pphRateId : (row.pph_rate_id ?? defaultPphId),
      };
    },
    [taxDrafts, defaultPphId],
  );

  const handleApprove = useCallback(
    async (row: PromoEntryRow) => {
      const isOffInv = row.jenis_promo === "OFF_INVOICE";
      const tax = getRowTax(row);
      if (isOffInv && !tax.ppnType) {
        setActionError("Pilih Jenis PPN untuk entri OFF_INVOICE sebelum menyetujui.");
        return;
      }
      setBusyId(row.id);
      setActionError(null);
      try {
        await approvePromoEntry(
          row.id,
          isOffInv
            ? {
                ppn_type: tax.ppnType as PpnType,
                pph_rate_id: tax.pphRateId || null,
              }
            : undefined,
        );
        await load();
      } catch (err) {
        setActionError(getApiErrorMessage(err, "Gagal menyetujui entri."));
      } finally {
        setBusyId(null);
      }
    },
    [getRowTax, load],
  );

  const handleReject = async () => {
    if (!rejecting) return;
    if (reason.trim().length < 10) {
      setReasonError("Alasan penolakan minimal 10 karakter.");
      return;
    }
    setBusyId(rejecting.id);
    setActionError(null);
    try {
      await rejectPromoEntry(rejecting.id, reason.trim());
      setRejecting(null);
      setReason("");
      await load();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menolak entri."));
    } finally {
      setBusyId(null);
    }
  };

  const handleApproveBatch = useCallback(
    async (batch: ImportBatchItem) => {
      setBatchBusyId(batch.id);
      setActionError(null);
      try {
        await approveImportBatch(batch.id);
        await loadBatches();
      } catch (err) {
        setActionError(
          getApiErrorMessage(err, "Gagal menyetujui dan memposting batch."),
        );
      } finally {
        setBatchBusyId(null);
      }
    },
    [loadBatches],
  );

  const handleRejectBatch = async () => {
    if (!rejectingBatch) return;
    if (batchReason.trim().length < 10) {
      setBatchReasonError("Alasan penolakan minimal 10 karakter.");
      return;
    }
    setBatchBusyId(rejectingBatch.id);
    setActionError(null);
    try {
      await rejectImportBatch(rejectingBatch.id, batchReason.trim());
      setRejectingBatch(null);
      setBatchReason("");
      setBatchReasonError(null);
      await loadBatches();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menolak batch."));
    } finally {
      setBatchBusyId(null);
    }
  };

  const rows = list?.data ?? [];
  const ownEntry = (row: PromoEntryRow) =>
    Boolean(row.created_by) &&
    (row.created_by === user?.username || row.created_by === user?.full_name);

  const columns = useMemo<DataTableColumn<PromoEntryRow>[]>(
    () => [
      {
        key: "kode_promo",
        header: "Kode Promo",
        accessor: (r) => r.kode_promo,
        primary: true,
        cell: (r) => (
          <Link
            to={`/promo/entri/${r.id}`}
            state={{ row: r }}
            className="font-medium text-neutral-900 underline-offset-4 hover:underline dark:text-neutral-100"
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
          <span className="block truncate max-w-[240px]" title={r.nama_promo}>
            {r.nama_promo}
          </span>
        ),
        width: "2fr",
      },
      {
        key: "outlet_name",
        header: "Outlet",
        accessor: (r) => r.outlet_name ?? "-",
        cell: (r) => (
          <span className="block truncate max-w-[150px]" title={r.outlet_name ?? undefined}>
            {r.outlet_name ?? "–"}
          </span>
        ),
        width: "150px",
      },
      {
        key: "nominal",
        header: "Nominal & Pajak",
        align: "right",
        accessor: (r) => r.nominal,
        cell: (r) => {
          const isOffInv = r.jenis_promo === "OFF_INVOICE";
          const tax = getRowTax(r);
          const pphRateVal =
            pphRates.find((p) => p.id === tax.pphRateId)?.rate ?? r.pph_rate ?? 0;
          const ppnRateVal = r.ppn_rate ?? effectivePpnRate;
          const bd = computeTaxBreakdown(
            r.nominal,
            tax.ppnType || (isOffInv ? "" : "PPN_KELUARAN"),
            ppnRateVal,
            pphRateVal,
          );
          return (
            <div className="space-y-0.5 text-right">
              <div className="tabular font-medium text-neutral-900 dark:text-neutral-100">
                {formatRupiah(r.nominal)}
              </div>
              <div className="text-[10px] text-neutral-500 tabular">
                DPP {formatRupiah(bd.dpp)} · PPN {formatRupiah(bd.ppnIncludedInfo)} · PPh {formatRupiah(bd.pphAmount)}
              </div>
            </div>
          );
        },
        width: "225px",
      },
      {
        key: "tax_curation",
        header: "Kurasi Pajak (PPN & PPh)",
        sortable: false,
        accessor: (r) => r.ppn_type ?? "",
        cell: (r) => {
          const isOffInv = r.jenis_promo === "OFF_INVOICE";
          const isOwn = ownEntry(r);
          const tax = getRowTax(r);
          if (!isOffInv) {
            return (
              <div className="text-[11px] text-neutral-600 dark:text-neutral-300">
                <div>{PPN_TYPE_LABEL[r.ppn_type ?? "PPN_KELUARAN"] ?? "PPN Keluaran"}</div>
                <div className="text-[10px] text-neutral-400">
                  {r.pph_name || `PPh ${r.pph_rate ?? 0}%`}
                </div>
              </div>
            );
          }
          return (
            <div
              className="flex flex-col gap-1"
              onClick={(e) => e.stopPropagation()}
            >
              <select
                value={tax.ppnType}
                disabled={isOwn || busyId === r.id}
                onChange={(e) =>
                  setTaxDrafts((prev) => ({
                    ...prev,
                    [r.id]: {
                      ppnType: e.target.value as PpnType | "",
                      pphRateId: tax.pphRateId,
                    },
                  }))
                }
                className="h-7 rounded border border-neutral-200 bg-white px-2 text-[11px] text-neutral-800 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100"
              >
                <option value="">-- Pilih PPN (Wajib) --</option>
                {ppnTypes.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <select
                value={tax.pphRateId}
                disabled={isOwn || busyId === r.id}
                onChange={(e) =>
                  setTaxDrafts((prev) => ({
                    ...prev,
                    [r.id]: {
                      ppnType: tax.ppnType,
                      pphRateId: e.target.value,
                    },
                  }))
                }
                className="h-7 rounded border border-neutral-200 bg-white px-2 text-[11px] text-neutral-800 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100"
              >
                {pphRates.length === 0 && <option value="">Tanpa PPh (0%)</option>}
                {pphRates.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>
          );
        },
        width: "240px",
      },
      {
        key: "status",
        header: "Status",
        accessor: (r) => r.status,
        cell: (r) => <StatusBadge status={r.status} />,
        width: "125px",
      },
      {
        key: "actions",
        header: "Aksi",
        align: "right",
        sortable: false,
        cell: (r) => {
          const isOwn = ownEntry(r);
          if (isOwn) {
            return <span className="text-xs text-neutral-400">Entri sendiri</span>;
          }
          const isOffInv = r.jenis_promo === "OFF_INVOICE";
          const tax = getRowTax(r);
          const missingPpnType = isOffInv && !tax.ppnType;
          return (
            <div className="flex items-center justify-end gap-1.5">
              <Button
                variant="outline"
                size="sm"
                disabled={busyId === r.id || missingPpnType}
                title={
                  missingPpnType
                    ? "Pilih Jenis PPN terlebih dahulu untuk OFF_INVOICE"
                    : "Setujui entri"
                }
                onClick={(e) => {
                  e.stopPropagation();
                  void handleApprove(r);
                }}
                leftIcon={<Check className="size-3.5 text-emerald-600" />}
                className="whitespace-nowrap"
              >
                Setujui
              </Button>
              <Button
                variant="destructive"
                size="sm"
                disabled={busyId === r.id}
                onClick={(e) => {
                  e.stopPropagation();
                  setRejecting(r);
                  setReason("");
                  setReasonError(null);
                  setActionError(null);
                }}
                leftIcon={<X className="size-3.5" />}
                className="whitespace-nowrap"
              >
                Tolak
              </Button>
            </div>
          );
        },
        width: "195px",
      },
    ],
    [busyId, user?.username, user?.full_name, handleApprove, getRowTax, pphRates, effectivePpnRate]
  );

  const batchColumns = useMemo<DataTableColumn<ImportBatchItem>[]>(
    () => [
      {
        key: "filename",
        header: "Nama File",
        accessor: (r) => r.filename,
        primary: true,
        cell: (r) => (
          <Link
            to={`/import/${r.id}`}
            className="font-medium text-neutral-900 underline-offset-4 hover:underline dark:text-neutral-100"
          >
            <span className="block max-w-[300px] truncate" title={r.filename}>
              {r.filename}
            </span>
          </Link>
        ),
        width: "2fr",
      },
      {
        key: "rows",
        header: "Baris",
        accessor: (r) => r.total_rows,
        cell: (r) => (
          <div className="space-y-0.5">
            <div className="tabular font-medium text-neutral-900 dark:text-neutral-100">
              {r.total_rows} baris
            </div>
            <div className="text-[11px] text-neutral-500">
              {r.valid_rows ?? 0} valid · {r.warning_rows ?? 0} warning
            </div>
          </div>
        ),
        width: "150px",
      },
      {
        key: "submitted_by_name",
        header: "Diajukan Oleh",
        accessor: (r) => r.submitted_by_name ?? r.created_by_name ?? "-",
        cell: (r) => (
          <span className="block max-w-[180px] truncate">
            {r.submitted_by_name ?? r.created_by_name ?? "–"}
          </span>
        ),
        width: "180px",
      },
      {
        key: "submitted_at",
        header: "Waktu Pengajuan",
        accessor: (r) => r.submitted_at ?? "",
        cell: (r) => (
          <span className="tabular text-xs text-neutral-600 dark:text-neutral-300">
            {r.submitted_at
              ? new Date(r.submitted_at).toLocaleString("id-ID")
              : "–"}
          </span>
        ),
        width: "170px",
      },
      {
        key: "status",
        header: "Status",
        accessor: (r) => r.status,
        cell: (r) => <StatusBadge status={r.status} />,
        width: "130px",
      },
      {
        key: "actions",
        header: "Aksi",
        align: "right",
        sortable: false,
        cell: (r) => {
          const isOwnSubmission =
            Boolean(user?.id) &&
            (r.submitted_by === user?.id || r.created_by === user?.id);
          if (isOwnSubmission && !user?.is_admin) {
            return (
              <span className="text-xs text-neutral-400">Pengajuan sendiri</span>
            );
          }
          return (
            <div className="flex items-center justify-end gap-1.5">
              <Link
                to={`/import/${r.id}`}
                className="inline-flex h-8 items-center rounded-lg border border-neutral-200 px-3 text-xs font-medium text-neutral-700 hover:bg-neutral-50 dark:border-neutral-700 dark:text-neutral-200 dark:hover:bg-neutral-800"
              >
                Tinjau
              </Link>
              <Button
                variant="outline"
                size="sm"
                disabled={batchBusyId === r.id}
                onClick={(e) => {
                  e.stopPropagation();
                  void handleApproveBatch(r);
                }}
                leftIcon={<Check className="size-3.5 text-emerald-600" />}
              >
                Setujui
              </Button>
              <Button
                variant="destructive"
                size="sm"
                disabled={batchBusyId === r.id}
                onClick={(e) => {
                  e.stopPropagation();
                  setRejectingBatch(r);
                  setBatchReason("");
                  setBatchReasonError(null);
                  setActionError(null);
                }}
                leftIcon={<X className="size-3.5" />}
              >
                Tolak
              </Button>
            </div>
          );
        },
        width: "290px",
      },
    ],
    [batchBusyId, user?.id, user?.is_admin, handleApproveBatch]
  );

  return (
    <div>
      <PageHeader
        title="Antrean Approval"
        description={
          tab === "ENTRI"
            ? "Daftar entri promo yang menunggu approval di divisi ini. Pembuat entri tidak dapat approve miliknya sendiri."
            : "Daftar batch Monitoring FCID yang menunggu approval di divisi ini. Persetujuan akan langsung memposting batch ke Master Promo."
        }
        actions={
          <div className="flex items-center gap-2">
            <div className="w-64">
              <Input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder={
                  tab === "ENTRI" ? "Cari kode / nama…" : "Cari nama file…"
                }
                leftIcon={<Search className="size-4 text-neutral-400" />}
              />
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                void (tab === "ENTRI" ? load() : loadBatches())
              }
              disabled={tab === "ENTRI" ? loading : batchLoading}
              leftIcon={<RefreshCw className="size-4" />}
            >
              Muat Ulang
            </Button>
          </div>
        }
      />

      <div className="mb-4 flex w-fit items-center gap-1.5 rounded-lg border border-neutral-200 bg-neutral-100 p-1 dark:border-neutral-800 dark:bg-neutral-900">
        <button
          type="button"
          onClick={() => {
            setTab("ENTRI");
            setActionError(null);
          }}
          className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
            tab === "ENTRI"
              ? "bg-white text-neutral-900 dark:bg-neutral-800 dark:text-neutral-100"
              : "text-neutral-500 hover:text-neutral-900 dark:hover:text-neutral-100"
          }`}
        >
          Entri Promo
        </button>
        <button
          type="button"
          onClick={() => {
            setTab("FCID");
            setActionError(null);
          }}
          className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
            tab === "FCID"
              ? "bg-white text-neutral-900 dark:bg-neutral-800 dark:text-neutral-100"
              : "text-neutral-500 hover:text-neutral-900 dark:hover:text-neutral-100"
          }`}
        >
          Batch Monitoring FCID
        </button>
      </div>

      {actionError && (
        <div
          role="alert"
          className="mb-4 rounded-xl bg-red-50 p-3 text-xs text-red-700 border border-red-200 dark:bg-red-950/30 dark:border-red-900/50 dark:text-red-300"
        >
          {actionError}
        </div>
      )}

      {tab === "ENTRI" ? (
        error ? (
          <ErrorState message={error} onRetry={() => void load()} />
        ) : loading ? (
          <div className="rounded-2xl border border-neutral-200/70 bg-white p-6 dark:border-neutral-800/70 dark:bg-neutral-900">
            <Skeleton className="h-10 w-full mb-4" />
            <Skeleton className="h-12 w-full mb-2" />
            <Skeleton className="h-12 w-full mb-2" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : rows.length === 0 ? (
          <div className="rounded-2xl border border-neutral-200/70 bg-white p-12 text-center dark:border-neutral-800/70 dark:bg-neutral-900">
            <EmptyState
              title="Tidak ada entri menunggu"
              description={
                keyword
                  ? `Tidak ada entri menunggu yang cocok dengan "${keyword}". Hapus kata kunci untuk melihat seluruh antrean.`
                  : "Semua pengajuan entri promo di divisi ini sudah ditindaklanjuti."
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
              minWidth="1320px"
            />
          </div>
        )
      ) : batchError ? (
        <ErrorState message={batchError} onRetry={() => void loadBatches()} />
      ) : batchLoading ? (
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-6 dark:border-neutral-800/70 dark:bg-neutral-900">
          <Skeleton className="h-10 w-full mb-4" />
          <Skeleton className="h-12 w-full mb-2" />
          <Skeleton className="h-12 w-full mb-2" />
          <Skeleton className="h-12 w-full" />
        </div>
      ) : batches.length === 0 ? (
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-12 text-center dark:border-neutral-800/70 dark:bg-neutral-900">
          <EmptyState
            title="Tidak ada batch menunggu"
            description={
              keyword
                ? `Tidak ada batch Monitoring FCID yang cocok dengan "${keyword}". Hapus kata kunci untuk melihat seluruh antrean.`
                : "Semua pengajuan batch Monitoring FCID di divisi ini sudah ditindaklanjuti."
            }
          />
        </div>
      ) : (
        <div className="rounded-2xl border border-neutral-200/70 bg-white overflow-hidden dark:border-neutral-800/70 dark:bg-neutral-900">
          <DataTable
            rows={batches}
            columns={batchColumns}
            selectable={false}
            searchable={false}
            pageSize={Infinity}
            minWidth="1020px"
          />
        </div>
      )}

      {/* SettleModal for Rejecting */}
      <SettleModal
        open={Boolean(rejecting)}
        onClose={() => !busyId && setRejecting(null)}
        title={rejecting ? `Tolak entri ${rejecting.kode_promo}` : "Tolak entri"}
        description="Alasan penolakan minimal 10 karakter dan akan tersimpan di riwayat entri."
        footer={
          <div className="flex justify-end gap-2 w-full">
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setRejecting(null)}
              disabled={busyId === rejecting?.id}
            >
              Batal
            </Button>
            <Button
              size="sm"
              variant="destructive"
              isLoading={busyId === rejecting?.id}
              loadingText="Menyimpan…"
              onClick={() => void handleReject()}
            >
              Kirim Penolakan
            </Button>
          </div>
        }
      >
        <div className="space-y-2">
          <FormLabel required>Alasan Penolakan</FormLabel>
          <Textarea
            value={reason}
            onChange={(e) => {
              setReason(e.target.value);
              if (reasonError) setReasonError(null);
            }}
            rows={4}
            placeholder="Contoh: Dokumen kwitansi atau potongan harga tidak sesuai ketentuan."
            error={Boolean(reasonError)}
          />
          {reasonError && (
            <p className="text-xs text-rose-600 font-medium">{reasonError}</p>
          )}
        </div>
      </SettleModal>

      <SettleModal
        open={Boolean(rejectingBatch)}
        onClose={() => !batchBusyId && setRejectingBatch(null)}
        title={
          rejectingBatch
            ? `Tolak batch ${rejectingBatch.filename}`
            : "Tolak batch"
        }
        description="Alasan penolakan minimal 10 karakter dan akan tersimpan pada batch Monitoring FCID."
        footer={
          <div className="flex justify-end gap-2 w-full">
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setRejectingBatch(null)}
              disabled={batchBusyId === rejectingBatch?.id}
            >
              Batal
            </Button>
            <Button
              size="sm"
              variant="destructive"
              isLoading={batchBusyId === rejectingBatch?.id}
              loadingText="Menyimpan…"
              onClick={() => void handleRejectBatch()}
            >
              Kirim Penolakan
            </Button>
          </div>
        }
      >
        <div className="space-y-2">
          <FormLabel required>Alasan Penolakan</FormLabel>
          <Textarea
            value={batchReason}
            onChange={(e) => {
              setBatchReason(e.target.value);
              if (batchReasonError) setBatchReasonError(null);
            }}
            rows={4}
            placeholder="Contoh: Budget program belum sesuai dengan kesepakatan principal."
            error={Boolean(batchReasonError)}
          />
          {batchReasonError && (
            <p className="text-xs text-rose-600 font-medium">
              {batchReasonError}
            </p>
          )}
        </div>
      </SettleModal>
    </div>
  );
}
