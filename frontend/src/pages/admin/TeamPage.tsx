import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

const COLUMNS = ["Nama", "Username", "Peran", "Status"];

export default function TeamPage() {
  return (
    <div>
      <PageHeader
        title="Tim & akses"
        description="Daftar anggota dan peran di divisi aktif."
        actions={
          <button
            type="button"
            disabled
            title="Menunggu API backend"
            className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
          >
            Undang anggota
          </button>
        }
      />

      <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
        <table className="w-full text-left text-sm">
          <thead className="bg-ink-2 text-xs text-ink-10">
            <tr>
              {COLUMNS.map((column) => (
                <th key={column} className="px-4 py-2.5 font-normal">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
        </table>
        <EmptyState
          title="Data anggota belum tersedia"
          description="Endpoint manajemen anggota divisi belum ada di backend. Form undangan dan ubah peran disiapkan setelah endpoint tersedia."
        />
      </div>
      <p className="mt-3 text-xs text-ink-10">Menunggu API backend: GET /divisi/{`{id}`}/anggota, PATCH role, POST undangan.</p>
    </div>
  );
}
