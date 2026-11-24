import { useState } from "react";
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
import { useAuthStore } from "@/store/useAuthStore";
import { can, roleFor } from "@/lib/permissions";
import { Button } from "@/components/ui/button";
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

  const handleApprove = async () => {
    if (!id) return;
    setBusy(true);
    setActionError(null);
    try {
      await approvePromoEntry(id);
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
      label: "Perlakuan PPN",
      value: entry.is_ppn_included !== false ? "Include PPN" : "Exclude PPN",
    },
    { label: "Kriteria", value: entry.kriteria || "UMUM" },
    { label: "Dibuat Oleh", value: entry.created_by || "–" },
    {
      label: "Tanggal Input",
      value: entry.created_at ? new Date(entry.created_at).toLocaleString("id-ID") : "–",
    },
    ...(entry.pph_rate != null
      ? [{ label: "PPH Rate", value: `${entry.pph_rate}%` }]
      : []),
    ...(entry.pph_amount != null
      ? [{ label: "PPH", value: `Rp ${entry.pph_amount.toLocaleString("id-ID")}` }]
      : []),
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
          <div className="mt-6 flex flex-wrap gap-2 border-t border-line pt-4">
            <Button
              type="button"
              variant="default"
              onClick={() => void handleApprove()}
              disabled={busy}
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
        )}

        {rejectOpen && (
          <div className="mt-4 rounded-lg border border-line bg-ink-2 p-4">
            <label htmlFor="reject-reason" className="text-xs font-medium text-ink-11">
              Alasan Penolakan (minimal 10 karakter) *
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
