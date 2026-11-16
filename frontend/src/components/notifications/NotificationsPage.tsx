import { useState } from "react";
import { Inbox } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

const COLUMNS = ["Waktu", "Notifikasi", "Jenis", "Dibaca"];

/** B4 notification page. UI-only: no notification endpoint exists yet, so the list stays honestly empty. */
export default function NotificationsPage() {
  const [filter, setFilter] = useState("all");

  return (
    <div>
      <PageHeader
        title="Notifikasi"
        description="Pemberitahuan persetujuan, penolakan, dan job pemindaian. Belum ada endpoint notifikasi di backend."
        actions={
          <button
            type="button"
            disabled
            title="Menunggu API backend"
            aria-label="Tandai semua dibaca (menunggu API backend)"
            className="inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring disabled:opacity-60"
          >
            Tandai semua dibaca
          </button>
        }
      />

      <div className="mb-3 flex items-center gap-2">
        <label htmlFor="notification-filter" className="text-xs text-ink-10">
          Tampilkan
        </label>
        <select
          id="notification-filter"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
          className="h-9 rounded-lg bg-ink-3 px-3 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
        >
          <option value="all">Semua notifikasi</option>
          <option value="unread">Belum dibaca</option>
        </select>
      </div>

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
          title="Belum ada notifikasi"
          description="Halaman ini sudah siap. Notifikasi akan terisi setelah endpoint notifikasi tersedia dan peristiwa approval atau job berjalan."
          action={
            <span className="inline-flex items-center gap-1.5 text-xs text-ink-10">
              <Inbox className="size-3.5" aria-hidden="true" />
              Menunggu API backend
            </span>
          }
        />
      </div>

      <p className="mt-3 text-xs text-ink-10">Menunggu API backend: GET /notifications, PATCH /notifications/&#123;id&#125;/read.</p>
    </div>
  );
}
