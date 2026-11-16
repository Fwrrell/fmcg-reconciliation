import { Play, RotateCw } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

const COLUMNS = ["Job", "Divisi", "Berkas", "Status", "Progres", "Mulai"];

/** E11 job & worker operations. UI-only: job status is only readable per job id, not as a list. */
export default function PlatformJobsPage() {
  return (
    <div>
      <PageHeader
        title="Operasi job & worker"
        description="Pantau job pemindaian lintas divisi dan kendalikan worker intake."
        actions={
          <>
            <button
              type="button"
              disabled
              title="Menunggu API backend"
              aria-label="Muat ulang daftar job (menunggu API backend)"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] disabled:opacity-60"
            >
              <RotateCw className="size-4" aria-hidden="true" />
              Muat ulang
            </button>
            <button
              type="button"
              disabled
              title="Menunggu API backend"
              aria-label="Mulai worker (menunggu API backend)"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
            >
              <Play className="size-4" aria-hidden="true" />
              Mulai worker
            </button>
          </>
        }
      />

      <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
        <table className="w-full text-left text-sm">
          <thead className="bg-ink-2 text-xs text-ink-10">
            <tr>
              {COLUMNS.map((column) => (
                <th key={column} className="whitespace-nowrap px-4 py-2.5 font-normal">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
        </table>
        <EmptyState
          title="Belum ada data job"
          description="Backend hanya menyediakan detail job per ID (/promo/intake/jobs/{jobId}), belum daftar job lintas divisi. Job yang berjalan tetap bisa dipantau dari halaman scan masing-masing."
        />
      </div>

      <p className="mt-3 text-xs text-ink-10">
        Menunggu API backend: GET /admin/jobs, POST /admin/jobs/&#123;id&#125;/retry, POST /admin/worker/start, POST
        /admin/worker/stop.
      </p>
    </div>
  );
}
