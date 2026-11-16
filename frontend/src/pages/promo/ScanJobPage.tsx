import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Loader2, Play, Square } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ErrorState } from "@/components/common/ErrorState";
import { cancelIntakeJob, getApiErrorMessage, getIntakeJob, runIntakeJob } from "@/services/promo";
import type { IntakeJob } from "@/types/promo";
import { usePromoStore } from "@/store/usePromoStore";

const TERMINAL = new Set(["COMPLETED", "FAILED", "CANCELLED", "PARTIAL_FAILED"]);

export default function ScanJobPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const openEntriPromoModal = usePromoStore((state) => state.openEntriPromoModal);

  const [job, setJob] = useState<IntakeJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!jobId) return;
    try {
      const result = await getIntakeJob(jobId);
      setJob(result);
      setError(null);
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal memuat progres job."));
    } finally {
      setLoading(false);
    }
  }, [jobId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!job || TERMINAL.has(job.status)) return;
    const timer = window.setInterval(() => void load(), 2500);
    return () => window.clearInterval(timer);
  }, [job, load]);

  const handleRun = async () => {
    if (!jobId) return;
    setBusy(true);
    try {
      setJob(await runIntakeJob(jobId));
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal memproses job."));
    } finally {
      setBusy(false);
    }
  };

  const handleCancel = async () => {
    if (!jobId) return;
    setBusy(true);
    try {
      await cancelIntakeJob(jobId);
      await load();
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal membatalkan job."));
    } finally {
      setBusy(false);
    }
  };

  const progress = job?.progress;
  const percent = progress && progress.total > 0 ? Math.round(((progress.done + progress.failed) / progress.total) * 100) : 0;

  return (
    <div>
      <PageHeader
        title="Progres scan"
        description={job ? `Job ${job.id.slice(0, 8)} · ${progress?.total ?? 0} dokumen` : "Memuat job…"}
        actions={
          <>
            <button
              type="button"
              onClick={() => void handleRun()}
              disabled={busy || !job}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring disabled:opacity-60"
            >
              <Play className="size-4" />
              Proses sekarang
            </button>
            <button
              type="button"
              onClick={() => void handleCancel()}
              disabled={busy || !job}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg px-4 text-sm text-[var(--status-rejected-text)] focus-ring disabled:opacity-60"
            >
              <Square className="size-4" />
              Batalkan
            </button>
          </>
        }
      />

      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {loading && !job ? (
        <div className="flex items-center gap-2 rounded-xl bg-panel p-6 text-sm text-ink-11 shadow-[var(--shadow-card)]">
          <Loader2 className="size-4 animate-spin" />
          Memuat progres…
        </div>
      ) : job ? (
        <div className="flex flex-col gap-4">
          <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2 text-sm text-ink-12">
                <StatusBadge status={job.status} />
                <span className="text-ink-11">
                  {progress ? `${progress.done + progress.failed} dari ${progress.total}` : ""}
                </span>
              </div>
              <span className="tabular text-sm text-ink-11">{percent}%</span>
            </div>
            <div className="mt-3 h-2 overflow-hidden rounded-full bg-ink-3" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
              <div className="h-full rounded-full bg-ink-12 transition-[width] duration-300" style={{ width: `${percent}%` }} />
            </div>
            <p className="mt-2 text-xs text-ink-11">
              {progress ? `${progress.ready_for_submit_all} siap disubmit · ${progress.needs_review} perlu dicek · ${progress.failed} gagal` : ""}
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Link
                to="/"
                onClick={(event) => {
                  event.preventDefault();
                  openEntriPromoModal();
                }}
                className="inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring"
              >
                Buka kurasi
              </Link>
            </div>
          </div>

          <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
            <table className="w-full text-left text-sm">
              <thead className="bg-ink-2 text-xs text-ink-10">
                <tr>
                  <th className="px-4 py-2.5 font-normal">#</th>
                  <th className="px-4 py-2.5 font-normal">Status</th>
                  <th className="px-4 py-2.5 font-normal">Kode promo</th>
                  <th className="px-4 py-2.5 font-normal">Catatan</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--line)]">
                {job.items.map((item) => (
                  <tr key={item.item_id} className="h-[38px]">
                    <td className="px-4 py-2 text-ink-11">{item.seq}</td>
                    <td className="px-4 py-2">
                      <StatusBadge status={item.status} />
                    </td>
                    <td className="px-4 py-2 text-ink-12">{item.draft.kode_promo ?? "–"}</td>
                    <td className="px-4 py-2 text-ink-11">{item.last_error ?? "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </div>
  );
}
