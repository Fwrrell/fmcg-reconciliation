import { useQuery } from "@tanstack/react-query";
import { CircleCheck, CircleAlert, RotateCw, Server } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorState } from "@/components/common/ErrorState";
import { api } from "@/services/api";
import { getApiErrorMessage } from "@/lib/errors";

interface SystemStatus {
  status: string;
  message: string;
}

const COMPONENTS = ["Basis data", "Worker intake", "Antrian job"];

/** E12 system status. The only platform screen with a real endpoint: `GET /api/status`. */
export default function PlatformStatusPage() {
  const statusQuery = useQuery({
    queryKey: ["system-status"],
    queryFn: async () => {
      const response = await api.get<SystemStatus>("/status");
      return response.data;
    },
    refetchOnMount: "always",
  });

  const checkedAt = statusQuery.dataUpdatedAt
    ? new Date(statusQuery.dataUpdatedAt).toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" })
    : "—";
  const operational = statusQuery.data?.status === "OK";

  return (
    <div>
      <PageHeader
        title="Status sistem"
        description="Koneksi UI ke backend dan status komponen yang tersedia."
        actions={
          <button
            type="button"
            onClick={() => void statusQuery.refetch()}
            disabled={statusQuery.isFetching}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] transition-colors hover:bg-ink-2 focus-ring disabled:opacity-60"
          >
            <RotateCw className={`size-4 ${statusQuery.isFetching ? "animate-spin motion-reduce:animate-none" : ""}`} aria-hidden="true" />
            {statusQuery.isFetching ? "Memeriksa…" : "Periksa ulang"}
          </button>
        }
      />

      {statusQuery.isError ? (
        <ErrorState
          message={getApiErrorMessage(statusQuery.error, "Status backend tidak dapat dimuat.")}
          onRetry={() => void statusQuery.refetch()}
        />
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          <section className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
            <div className="flex items-center gap-2 text-ink-11">
              <Server className="size-4" aria-hidden="true" />
              <h2 className="text-base text-ink-12">Backend API</h2>
            </div>

            {statusQuery.isLoading ? (
              <p className="mt-3 text-sm text-ink-11">Memeriksa status…</p>
            ) : (
              <>
                <div className="mt-3 flex items-center gap-2">
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs ${
                      operational
                        ? "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]"
                        : "bg-[var(--status-rejected-tint)] text-[var(--status-rejected-text)]"
                    }`}
                  >
                    {operational ? (
                      <CircleCheck className="size-3.5" aria-hidden="true" />
                    ) : (
                      <CircleAlert className="size-3.5" aria-hidden="true" />
                    )}
                    {operational ? "Operasional" : (statusQuery.data?.status ?? "Tidak diketahui")}
                  </span>
                  <span className="text-xs text-ink-10">Diperiksa pukul {checkedAt}</span>
                </div>
                <p className="mt-2 text-sm text-ink-11">{statusQuery.data?.message ?? "—"}</p>
              </>
            )}
          </section>

          <section className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
            <h2 className="text-base text-ink-12">Komponen lain</h2>
            <ul className="mt-2 divide-y divide-[var(--line)]">
              {COMPONENTS.map((component) => (
                <li key={component} className="flex items-center justify-between py-2.5">
                  <span className="text-sm text-ink-12">{component}</span>
                  <span className="tabular text-sm text-ink-10">—</span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-xs text-ink-10">Detail komponen menunggu API backend: GET /admin/system.</p>
          </section>
        </div>
      )}
    </div>
  );
}
