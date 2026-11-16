import { useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { approvePromoEntry, getApiErrorMessage, rejectPromoEntry, type PromoEntryRow } from "@/services/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { can, roleFor } from "@/lib/permissions";

type LocationState = { row?: PromoEntryRow } | null;

const FIELD_LABEL: Array<{ key: keyof PromoEntryRow; label: string }> = [
  { key: "kode_promo", label: "Kode promo" },
  { key: "nama_promo", label: "Nama promo" },
  { key: "jenis_promo", label: "Jenis" },
  { key: "periode", label: "Periode" },
  { key: "outlet_name", label: "Outlet" },
  { key: "no_dokumen", label: "No. dokumen" },
  { key: "tgl_dokumen", label: "Tanggal dokumen" },
  { key: "source", label: "Sumber" },
];

export default function EntriDetailPage() {
  const { id } = useParams<{ id: string }>();
  const location = useLocation();
  const row = (location.state as LocationState)?.row;

  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const role = roleFor(divisions, activeDivisionId);

  const [status, setStatus] = useState(row?.status ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rejectOpen, setRejectOpen] = useState(false);
  const [reason, setReason] = useState("");

  const handleApprove = async () => {
    if (!id) return;
    setBusy(true);
    setError(null);
    try {
      await approvePromoEntry(id);
      setStatus("APPROVED");
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal menyetujui entri."));
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    if (!id) return;
    if (reason.trim().length < 10) {
      setError("Alasan penolakan minimal 10 karakter.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await rejectPromoEntry(id, reason.trim());
      setStatus("REJECTED");
      setRejectOpen(false);
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal menolak entri."));
    } finally {
      setBusy(false);
    }
  };

  if (!row) {
    return (
      <div>
        <PageHeader title="Detail entri" />
        <EmptyState
          title="Detail tidak tersedia"
          description="Buka entri ini dari halaman Monitoring agar data terisi. Endpoint detail entri belum tersedia di backend."
          action={
            <Link to="/promo/monitoring" className="inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring">
              Ke Monitoring
            </Link>
          }
        />
      </div>
    );
  }

  const canDecide = status === "SUBMITTED" && can(role, "approval.write");

  return (
    <div>
      <PageHeader
        title={row.kode_promo || "Detail entri"}
        description={`${row.nama_promo} · ${row.divisi ?? "-"}`}
        actions={
          <Link to="/promo/monitoring" className="inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm text-ink-11 focus-ring">
            <ArrowLeft className="size-4" />
            Kembali
          </Link>
        }
      />

      {error && <ErrorState message={error} />}

      <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
        <div className="mb-3 flex items-center gap-2">
          <StatusBadge status={status || row.status} />
          <span className="tabular text-sm text-ink-12">Rp {row.nominal.toLocaleString("id-ID")}</span>
        </div>

        <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
          {FIELD_LABEL.map((field) => (
            <div key={field.key} className="flex items-baseline justify-between gap-3 border-b border-line py-1.5">
              <dt className="text-xs text-ink-10">{field.label}</dt>
              <dd className="text-sm text-ink-12">{String(row[field.key] ?? "–")}</dd>
            </div>
          ))}
        </dl>

        {row.reject_reason && (
          <p className="mt-3 rounded-lg bg-[var(--status-rejected-tint)] px-3 py-2 text-xs text-[var(--status-rejected-text)]">
            Alasan ditolak: {row.reject_reason}
          </p>
        )}

        {canDecide && (
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void handleApprove()}
              disabled={busy}
              className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] focus-ring disabled:opacity-60"
            >
              Setujui
            </button>
            <button
              type="button"
              onClick={() => setRejectOpen(true)}
              disabled={busy}
              className="inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-[var(--status-rejected-text)] shadow-[var(--shadow-button)] focus-ring disabled:opacity-60"
            >
              Tolak
            </button>
          </div>
        )}

        {rejectOpen && (
          <div className="mt-4 rounded-lg bg-ink-2 p-3">
            <label htmlFor="reject-reason" className="text-xs text-ink-11">
              Alasan penolakan (minimal 10 karakter)
            </label>
            <textarea
              id="reject-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              rows={3}
              className="mt-1 w-full rounded-lg bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
            <div className="mt-2 flex gap-2">
              <button
                type="button"
                onClick={() => void handleReject()}
                disabled={busy}
                className="inline-flex h-8 items-center rounded-lg bg-[var(--status-rejected-solid)] px-3 text-xs text-[var(--red-contrast)] focus-ring disabled:opacity-60"
              >
                Kirim penolakan
              </button>
              <button type="button" onClick={() => setRejectOpen(false)} className="inline-flex h-8 items-center rounded-lg px-3 text-xs text-ink-11 focus-ring">
                Batal
              </button>
            </div>
          </div>
        )}

        <p className="mt-4 text-xs text-ink-10">
          Kolom claim/CN belum tersedia — masuk di tahap berikutnya. Riwayat audit entri belum ditampilkan pada versi ini.
        </p>
      </div>
    </div>
  );
}
