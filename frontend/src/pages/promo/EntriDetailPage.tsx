import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Edit3, FileText, History, Info, Loader2 } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import {
  approvePromoEntry,
  getApiErrorMessage,
  getPromoEntryDetail,
  rejectPromoEntry,
  type PromoEntryRow,
  type PromoEntryDetail,
} from "@/services/promo";
import { getTaxOptions, type PphRateItem, type TaxOptionPpnType } from "@/services/admin";
import { PPN_TYPE_LABEL, PPN_TYPE_OPTIONS, computeTaxBreakdown, formatRupiah } from "@/lib/promo";
import type { PpnType } from "@/types/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { can, roleFor } from "@/lib/permissions";
import { Button } from "@/components/ui/button";
import { RequiredMark } from "@/components/ui/form";
import { EditPromoEntryModal } from "@/components/entri-promo/EditPromoEntryModal";

type LocationState = { row?: PromoEntryRow } | null;

export default function EntriDetailPage() {
  const { id } = useParams<{ id: string }>();
  const location = useLocation();
  const queryClient = useQueryClient();
  const stateRow = (location.state as LocationState)?.row;

  const currentUser = useAuthStore((state) => state.user);
  const isAdmin = useAuthStore((state) => state.isAdmin);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const role = roleFor(divisions, activeDivisionId);

  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [rejectOpen, setRejectOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [curatePpnType, setCuratePpnType] = useState<PpnType | "">("");
  const [curatePphRateId, setCuratePphRateId] = useState<string>("");
  const [pphRates, setPphRates] = useState<PphRateItem[]>([]);
  const [ppnTypes, setPpnTypes] = useState<TaxOptionPpnType[]>(
    PPN_TYPE_OPTIONS.map((o) => ({
      value: o.value,
      label: o.label,
      is_ppn_included: o.value === "PPN_MASUKAN" || o.value === "PPN_DIRECT",
    })),
  );
  const [effectivePpnRate, setEffectivePpnRate] = useState<number>(11);

  const {
    data: entry,
    isLoading,
    error: queryError,
    refetch,
  } = useQuery<PromoEntryDetail>({
    queryKey: ["promo-entry", id],
    queryFn: () => getPromoEntryDetail(id!),
    enabled: Boolean(id),
    initialData: stateRow
      ? ({
          ...stateRow,
          is_ppn_included: true,
          created_by_id: null,
          kriteria: "UMUM",
          confidence_min: null,
          provenance: {},
          submitted_at: null,
          approved_at: null,
          approved_by: null,
          document: null,
          audit_trail: [],
        } as unknown as PromoEntryDetail)
      : undefined,
  });

  useEffect(() => {
    if (!activeDivisionId) return;
    let cancelled = false;
    void getTaxOptions(activeDivisionId)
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
  }, [activeDivisionId]);

  useEffect(() => {
    if (!entry) return;
    setCuratePpnType(entry.ppn_type ?? "");
    const defPph = pphRates.find((r) => r.is_default)?.id ?? pphRates[0]?.id ?? "";
    setCuratePphRateId(entry.pph_rate_id ?? defPph);
  }, [entry?.id, entry?.ppn_type, entry?.pph_rate_id, pphRates]);

  const handleApprove = async () => {
    if (!id || !entry) return;
    const isOffInv = entry.jenis_promo === "OFF_INVOICE";
    if (isOffInv && !curatePpnType) {
      setActionError("Pilih Jenis PPN terlebih dahulu sebelum menyetujui entri OFF_INVOICE.");
      return;
    }
    setBusy(true);
    setActionError(null);
    try {
      await approvePromoEntry(
        id,
        isOffInv
          ? {
              ppn_type: curatePpnType as PpnType,
              pph_rate_id: curatePphRateId || null,
            }
          : undefined,
      );
      await queryClient.invalidateQueries({ queryKey: ["promo-entry", id] });
      await refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menyetujui entri."));
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    if (!id) return;
    if (reason.trim().length < 10) {
      setActionError("Alasan penolakan minimal 10 karakter.");
      return;
    }
    setBusy(true);
    setActionError(null);
    try {
      await rejectPromoEntry(id, reason.trim());
      setRejectOpen(false);
      setReason("");
      await queryClient.invalidateQueries({ queryKey: ["promo-entry", id] });
      await refetch();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Gagal menolak entri."));
    } finally {
      setBusy(false);
    }
  };

  if (isLoading && !entry) {
    return (
      <div className="flex h-64 items-center justify-center">
        <Loader2 className="size-8 animate-spin text-ink-8" />
      </div>
    );
  }

  if (queryError || !entry) {
    return (
      <div>
        <PageHeader title="Detail entri" />
        <EmptyState
          title="Detail tidak ditemukan"
          description={
            queryError
              ? getApiErrorMessage(queryError, "Gagal memuat detail entri.")
              : "Data entri dengan ID tersebut tidak ditemukan."
          }
          action={
            <Link
              to="/promo/monitoring"
              className="inline-flex h-9 items-center rounded-lg border border-line bg-panel px-4 text-sm text-ink-12 focus-ring"
            >
              Ke Monitoring
            </Link>
          }
        />
      </div>
    );
  }

  const isMaker =
    (currentUser?.id && entry.created_by_id === currentUser.id) ||
    (currentUser?.username && entry.created_by === currentUser.username);

  const canApproveRole = can(role, "approval.write");
  const isSelfApproval = isMaker && !isAdmin;
  const canDecide = entry.status === "SUBMITTED" && canApproveRole && !isSelfApproval;
  const canEdit =
    (entry.status === "DRAFT" || entry.status === "REJECTED") &&
    (isMaker || isAdmin);

  const fieldList: Array<{ label: string; value: string | React.ReactNode }> = [
    { label: "Kode Promo", value: entry.kode_promo || "–" },
    { label: "Nama Promo", value: entry.nama_promo || "–" },
    { label: "Jenis Promo", value: entry.jenis_promo || "–" },
    { label: "Periode", value: entry.periode || "–" },
    { label: "Outlet / Toko", value: entry.outlet_name || "–" },
    { label: "No. Dokumen", value: entry.no_dokumen || "–" },
    {
      label: "Tanggal Dokumen",
      value: entry.tgl_dokumen ? entry.tgl_dokumen.slice(0, 10) : "–",
    },
    { label: "Sumber Entri", value: entry.source || "–" },
    {
      label: "Jenis PPN",
      value: entry.ppn_type
        ? `${PPN_TYPE_LABEL[entry.ppn_type] ?? entry.ppn_type} (${entry.ppn_rate ?? effectivePpnRate}%)`
        : "Belum ditentukan (Menunggu Approval)",
    },
    {
      label: "DPP",
      value: entry.dpp_amount != null ? formatRupiah(entry.dpp_amount) : "–",
    },
    {
      label: "PPN Terurai",
      value: entry.ppn_amount != null ? formatRupiah(entry.ppn_amount) : "–",
    },
    { label: "Kriteria", value: entry.kriteria || "UMUM" },
    { label: "Dibuat Oleh", value: entry.created_by || "–" },
    {
      label: "Tanggal Input",
      value: entry.created_at ? new Date(entry.created_at).toLocaleString("id-ID") : "–",
    },
    {
      label: "PPh",
      value:
        entry.pph_amount != null
          ? `${entry.pph_name ? `${entry.pph_name} · ` : ""}${formatRupiah(entry.pph_amount)}`
          : "–",
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title={entry.kode_promo || "Detail entri"}
        description={`${entry.nama_promo} · ${entry.divisi ?? "-"}`}
        actions={
          <div className="flex items-center gap-2">
            {canEdit && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setEditModalOpen(true)}
              >
                <Edit3 className="mr-1.5 size-4" />
                {entry.status === "REJECTED" ? "Perbaiki & Ajukan Ulang" : "Edit Entri"}
              </Button>
            )}
            <Link
              to="/promo/monitoring"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-panel px-3 text-sm text-ink-11 hover:text-ink-12 focus-ring"
            >
              <ArrowLeft className="size-4" />
              Kembali
            </Link>
          </div>
        }
      />

      {actionError && <ErrorState message={actionError} />}

      {/* Main card */}
      <div className="rounded-xl border border-line bg-panel p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
          <div className="flex items-center gap-3">
            <StatusBadge status={entry.status} />
            <span className="text-xl font-semibold tabular text-ink-12">
              Rp {entry.nominal.toLocaleString("id-ID")}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-4 text-xs text-ink-10">
            {entry.created_at && (
              <span>
                Tanggal Input: {new Date(entry.created_at).toLocaleString("id-ID")}
              </span>
            )}
            {entry.submitted_at && (
              <span>
                Diajukan: {new Date(entry.submitted_at).toLocaleString("id-ID")}
              </span>
            )}
          </div>
        </div>

        {entry.reject_reason && (
          <div className="mb-5 rounded-lg border border-[var(--status-rejected-border)] bg-[var(--status-rejected-tint)] p-3 text-xs text-[var(--status-rejected-text)]">
            <span className="font-semibold">Alasan Penolakan: </span>
            {entry.reject_reason}
          </div>
        )}

        {isSelfApproval && entry.status === "SUBMITTED" && (
          <div className="mb-5 flex items-center gap-2 rounded-lg border border-amber-300/30 bg-amber-500/10 p-3 text-xs text-amber-500">
            <Info className="size-4 shrink-0" />
            <span>
              <strong>Maker-checker:</strong> Anda pembuat entri ini, sehingga persetujuan harus dilakukan oleh reviewer / validator lain.
            </span>
          </div>
        )}

        <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
          {fieldList.map((field, i) => (
            <div
              key={i}
              className="flex items-baseline justify-between gap-3 border-b border-line py-2 text-sm"
            >
              <dt className="text-xs font-medium text-ink-10">{field.label}</dt>
              <dd className="text-right font-medium text-ink-12">{field.value}</dd>
            </div>
          ))}
        </dl>

        {/* Outstanding & Penggunaan Dana Entri Promo */}
        <div className="mt-6 rounded-xl border border-line bg-ink-2/60 p-4 space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-line bg-panel p-3">
              <p className="text-[11px] font-medium text-ink-10">Nominal Kwitansi</p>
              <p className="mt-1 font-mono text-sm font-semibold text-ink-12">
                Rp {entry.nominal.toLocaleString("id-ID")}
              </p>
            </div>
            <div className="rounded-lg border border-line bg-panel p-3">
              <p className="text-[11px] font-medium text-ink-10">Terpakai (Realisasi + Claim Langsung)</p>
              <p className="mt-1 font-mono text-sm font-semibold text-ink-12">
                Rp {((entry.realized_amount ?? 0) + (entry.direct_claimed_amount ?? 0)).toLocaleString("id-ID")}
              </p>
              <p className="mt-0.5 text-[11px] text-ink-9">
                Realisasi Rp {(entry.realized_amount ?? 0).toLocaleString("id-ID")} · Claim Langsung Rp {(entry.direct_claimed_amount ?? 0).toLocaleString("id-ID")}
              </p>
            </div>
            <div className="rounded-lg border border-line bg-panel p-3">
              <p className="text-[11px] font-medium text-ink-10">Sisa (Outstanding)</p>
              <p className="mt-1 font-mono text-sm font-semibold text-emerald-600 dark:text-emerald-400">
                Rp {(entry.outstanding_amount ?? entry.nominal).toLocaleString("id-ID")}
              </p>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <h4 className="text-xs font-semibold text-ink-11">
                Alokasi ke Realisasi ({entry.realisasi_links?.length ?? 0})
              </h4>
              {entry.realisasi_links && entry.realisasi_links.length > 0 ? (
                <div className="mt-2 flex flex-wrap gap-2">
                  {entry.realisasi_links.map((link) => (
                    <Link
                      key={link.baris_id}
                      to={`/realisasi/${link.id}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100 dark:border-blue-800/60 dark:bg-blue-950/40 dark:text-blue-300"
                    >
                      <span>
                        {link.periode_month}
                        {link.no_nd ? ` · ${link.no_nd}` : ""}
                      </span>
                      <span className="font-mono font-semibold">
                        Rp {link.nominal.toLocaleString("id-ID")}
                      </span>
                      <span className="rounded bg-white/80 px-1 text-[10px] dark:bg-neutral-900">
                        {link.status}
                      </span>
                    </Link>
                  ))}
                </div>
              ) : (
                <p className="mt-1.5 text-xs text-ink-9">Belum dialokasikan ke Realisasi.</p>
              )}
            </div>

            <div>
              <h4 className="text-xs font-semibold text-ink-11">
                Alokasi ke Claim ({entry.claim_links?.length ?? 0})
              </h4>
              {entry.claim_links && entry.claim_links.length > 0 ? (
                <div className="mt-2 flex flex-wrap gap-2">
                  {entry.claim_links.map((link) => (
                    <Link
                      key={link.alokasi_id}
                      to={`/claim/${link.id}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-100 dark:border-emerald-800/60 dark:bg-emerald-950/40 dark:text-emerald-300"
                    >
                      <span>{link.no_claim}</span>
                      <span className="rounded bg-white/80 px-1 text-[10px] dark:bg-neutral-900">
                        {link.source === "DIRECT" ? "Langsung" : "via Realisasi"}
                      </span>
                      <span className="font-mono font-semibold">
                        Rp {link.nominal.toLocaleString("id-ID")}
                      </span>
                    </Link>
                  ))}
                </div>
              ) : (
                <p className="mt-1.5 text-xs text-ink-9">Belum dialokasikan ke Claim.</p>
              )}
            </div>
          </div>
        </div>

        {/* Lampiran Dokumen jika ada */}
        {entry.document && (
          <div className="mt-6 border-t border-line pt-4">
            <h4 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-ink-10">
              <FileText className="size-4 text-ink-9" />
              Dokumen Lampiran
            </h4>
            <div className="mt-2 flex items-center justify-between rounded-lg border border-line bg-ink-2 p-3">
              <div>
                <p className="text-sm font-medium text-ink-12">
                  {entry.document.original_name || "Dokumen Pendukung"}
                </p>
                <p className="text-xs text-ink-10">
                  {entry.document.mime_detected} ·{" "}
                  {entry.document.size_bytes
                    ? `${(entry.document.size_bytes / 1024).toFixed(1)} KB`
                    : ""}{" "}
                  {entry.document.page_count ? `· ${entry.document.page_count} hal` : ""}
                </p>
              </div>
              <a
                href={`/api/promo/documents/${entry.document.id}/preview`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex h-8 items-center rounded-lg border border-line bg-panel px-3 text-xs text-ink-12 hover:bg-ink-3 focus-ring"
              >
                Lihat Dokumen
              </a>
            </div>
          </div>
        )}

        {/* Decision Actions */}
        {canDecide && (
          <div className="mt-6 space-y-4 border-t border-line pt-4">
            {entry.jenis_promo === "OFF_INVOICE" && (() => {
              const chosenPphRate =
                pphRates.find((r) => r.id === curatePphRateId)?.rate ?? entry.pph_rate ?? 0;
              const ppnRateUsed = entry.ppn_rate ?? effectivePpnRate;
              const preview = computeTaxBreakdown(
                entry.nominal,
                curatePpnType,
                ppnRateUsed,
                chosenPphRate,
              );
              return (
                <div className="rounded-xl border border-amber-300/60 bg-amber-500/5 p-4 space-y-3">
                  <div className="text-xs font-semibold text-ink-12">
                    Kurasi Pajak Wajib (Off Invoice)
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="block text-[11px] font-medium text-ink-10 mb-1">
                        Jenis PPN ({ppnRateUsed}%)
                        <RequiredMark />
                      </label>
                      <select
                        value={curatePpnType}
                        onChange={(e) => setCuratePpnType(e.target.value as PpnType | "")}
                        className="h-9 w-full rounded-lg border border-line bg-panel px-2.5 text-xs text-ink-12"
                      >
                        <option value="">-- Pilih Jenis PPN --</option>
                        {ppnTypes.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block text-[11px] font-medium text-ink-10 mb-1">
                        Tarif PPh
                      </label>
                      <select
                        value={curatePphRateId}
                        onChange={(e) => setCuratePphRateId(e.target.value)}
                        className="h-9 w-full rounded-lg border border-line bg-panel px-2.5 text-xs text-ink-12"
                      >
                        {pphRates.length === 0 && <option value="">Tanpa PPh (0%)</option>}
                        {pphRates.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-2 rounded-lg border border-line bg-panel p-2.5 text-xs">
                    <div>
                      <span className="text-[11px] text-ink-10">DPP</span>
                      <p className="font-mono font-semibold text-ink-12">{formatRupiah(preview.dpp)}</p>
                    </div>
                    <div>
                      <span className="text-[11px] text-ink-10">PPN</span>
                      <p className="font-mono font-semibold text-ink-12">{formatRupiah(preview.ppnIncludedInfo)}</p>
                    </div>
                    <div>
                      <span className="text-[11px] text-ink-10">PPh</span>
                      <p className="font-mono font-semibold text-ink-12">{formatRupiah(preview.pphAmount)}</p>
                    </div>
                  </div>
                </div>
              );
            })()}
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="default"
                onClick={() => void handleApprove()}
                disabled={busy || (entry.jenis_promo === "OFF_INVOICE" && !curatePpnType)}
              >
                Setujui Entri
              </Button>
              <Button
                type="button"
                variant="outline"
                className="border-[var(--status-rejected-border)] text-[var(--status-rejected-text)] hover:bg-[var(--status-rejected-tint)]"
                onClick={() => setRejectOpen(true)}
                disabled={busy}
              >
                Tolak Entri
              </Button>
            </div>
          </div>
        )}

        {rejectOpen && (
          <div className="mt-4 rounded-lg border border-line bg-ink-2 p-4">
            <label htmlFor="reject-reason" className="text-xs font-medium text-ink-11">
              Alasan Penolakan (minimal 10 karakter)
              <RequiredMark />
            </label>
            <textarea
              id="reject-reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              rows={3}
              placeholder="Jelaskan alasan penolakan entri ini secara detail..."
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2.5 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
            <div className="mt-3 flex gap-2">
              <Button
                type="button"
                variant="destructive"
                size="sm"
                onClick={() => void handleReject()}
                disabled={busy}
              >
                Kirim Penolakan
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setRejectOpen(false)}
                disabled={busy}
              >
                Batal
              </Button>
            </div>
          </div>
        )}

        {/* Audit Trail Timeline */}
        {entry.audit_trail && entry.audit_trail.length > 0 && (
          <div className="mt-8 border-t border-line pt-4">
            <h4 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-ink-10">
              <History className="size-4 text-ink-9" />
              Riwayat Audit Entri
            </h4>
            <div className="mt-3 space-y-2">
              {entry.audit_trail.map((item, idx) => (
                <div
                  key={idx}
                  className="flex items-baseline justify-between rounded-lg border border-line/60 bg-ink-2/40 px-3 py-2 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-ink-12">{item.action}</span>
                    <span className="text-ink-10">oleh {item.actor || "Sistem"}</span>
                    {item.new_value && (
                      <span className="text-ink-11">({item.new_value})</span>
                    )}
                  </div>
                  <span className="tabular text-ink-10">
                    {new Date(item.ts).toLocaleString("id-ID")}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Edit modal */}
      {entry && (
        <EditPromoEntryModal
          open={editModalOpen}
          onClose={() => setEditModalOpen(false)}
          entry={entry}
          onSuccess={() => {
            void queryClient.invalidateQueries({ queryKey: ["promo-entry", id] });
            void refetch();
          }}
        />
      )}
    </div>
  );
}
