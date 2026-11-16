import { LogOut } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

const COLUMNS = ["Pengguna", "Perangkat", "IP", "Mulai", "Terakhir aktif", "Aksi"];

/** E9 active sessions & revoke. UI-only: no session-list endpoint; revoke-all stays disabled. */
export default function PlatformSessionsPage() {
  return (
    <div>
      <PageHeader
        title="Sesi aktif"
        description="Sesi login yang sedang berjalan lintas pengguna."
        actions={
          <button
            type="button"
            disabled
            title="Menunggu API backend"
            aria-label="Cabut semua sesi (menunggu API backend)"
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-4 text-sm text-[var(--status-rejected-text)] shadow-[var(--shadow-button)] disabled:opacity-60"
          >
            <LogOut className="size-4" aria-hidden="true" />
            Cabut semua sesi
          </button>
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
          title="Belum ada data sesi"
          description="Backend memakai token JWT, belum menyimpan daftar sesi. Halaman ini disiapkan untuk daftar sesi dan pencabutan per sesi."
        />
      </div>

      <p className="mt-3 text-xs text-ink-10">
        Menunggu API backend: GET /auth/sessions, DELETE /auth/sessions/&#123;id&#125;, DELETE /auth/sessions.
      </p>
    </div>
  );
}
