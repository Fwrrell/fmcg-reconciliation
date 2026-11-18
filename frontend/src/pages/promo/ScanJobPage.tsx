import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { Loader2, Play, Square } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ErrorState } from "@/components/common/ErrorState";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { Button } from "@/components/ui/button";
import { cancelIntakeJob, getApiErrorMessage, getIntakeJob, runIntakeJob } from "@/services/promo";
import type { IntakeJob, IntakeJobItem } from "@/types/promo";
import { usePromoStore } from "@/store/usePromoStore";

const TERMINAL = new Set(["COMPLETED", "FAILED", "CANCELLED", "PARTIAL_FAILED"]);

type JobItemRow = IntakeJobItem & { id: string };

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

  const rows: JobItemRow[] = useMemo(
    () => (job?.items ?? []).map((item) => ({ ...item, id: item.item_id })),
    [job?.items]
  );

  const columns = useMemo<DataTableColumn<JobItemRow>[]>(
    () => [
      {
        key: "seq",
        header: "#",
        accessor: (r) => r.seq,
        width: "60px",
      },
      {
        key: "status",
        header: "Status",
        accessor: (r) => r.status,
        cell: (r) => <StatusBadge status={r.status} />,
        width: "140px",
      },
      {
        key: "kode_promo",
        header: "Kode Promo",
        accessor: (r) => r.draft.kode_promo ?? "-",
        primary: true,
        cell: (r) => (
          <span className="font-medium text-neutral-900 dark:text-neutral-100">
            {r.draft.kode_promo ?? "–"}
          </span>
        ),
        width: "180px",
      },
      {
        key: "notes",
        header: "Catatan",
        accessor: (r) => r.last_error ?? "-",
        cell: (r) => (
          <span className="text-neutral-500">
            {r.last_error ?? "–"}
          </span>
        ),
        width: "2fr",
      },
    ],
    []
  );

  return (
    <div>
      <PageHeader
        title="Progres Scan"
        description={job ? `Job ${job.id.slice(0, 8)} · ${progress?.total ?? 0} dokumen` : "Memuat job…"}
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="primary"
              size="sm"
              onClick={() => void handleRun()}
              disabled={busy || !job}
              leftIcon={<Play className="size-4" />}
            >
              Proses Sekarang
            </Button>
            <Button
              variant="destructive"
              size="sm"
              onClick={() => void handleCancel()}
              disabled={busy || !job}
              leftIcon={<Square className="size-4" />}
            >
              Batalkan
            </Button>
          </div>
        }
      />

      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {loading && !job ? (
        <div className="flex items-center gap-2 rounded-2xl border border-neutral-200/70 bg-white p-6 text-sm text-neutral-500 dark:border-neutral-800/70 dark:bg-neutral-900">
          <Loader2 className="size-4 animate-spin" />
          Memuat progres…
        </div>
      ) : job ? (
        <div className="flex flex-col gap-5">
          <div className="rounded-2xl border border-neutral-200/70 bg-white p-5 dark:border-neutral-800/70 dark:bg-neutral-900">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5 text-sm font-medium">
                <StatusBadge status={job.status} />
                <span className="text-neutral-500">
                  {progress ? `${progress.done + progress.failed} dari ${progress.total}` : ""}
                </span>
              </div>
              <span className="tabular text-sm font-semibold text-neutral-700 dark:text-neutral-300">{percent}%</span>
            </div>
            <div className="mt-3 h-2 overflow-hidden rounded-full bg-neutral-100 dark:bg-neutral-800" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
              <div className="h-full rounded-full bg-primary transition-[width] duration-300" style={{ width: `${percent}%` }} />
            </div>
            <p className="mt-2.5 text-xs text-neutral-500">
              {progress ? `${progress.ready_for_submit_all} siap disubmit · ${progress.needs_review} perlu dicek · ${progress.failed} gagal` : ""}
            </p>
            <div className="mt-4">
              <Button
                variant="outline"
                size="sm"
                onClick={openEntriPromoModal}
              >
                Buka Kurasi
              </Button>
            </div>
          </div>

          <div className="rounded-2xl border border-neutral-200/70 bg-white overflow-hidden dark:border-neutral-800/70 dark:bg-neutral-900">
            <DataTable
              rows={rows}
              columns={columns}
              selectable={false}
              searchable={false}
              pageSize={Infinity}
            />
          </div>
        </div>
      ) : null}
    </div>
  );
}
