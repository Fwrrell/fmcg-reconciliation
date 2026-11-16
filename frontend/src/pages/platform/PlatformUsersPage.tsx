import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

export default function PlatformUsersPage() {
  return (
    <div>
      <PageHeader
        title="Pengguna platform"
        description="Daftar akun lintas divisi. Aksi tulis menunggu endpoint admin."
        actions={
          <button
            type="button"
            disabled
            title="Menunggu API backend"
            className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
          >
            Buat pengguna
          </button>
        }
      />

      <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
        <table className="w-full text-left text-sm">
          <thead className="bg-ink-2 text-xs text-ink-10">
            <tr>
              {["Nama", "Username", "Divisi", "Peran", "Status"].map((column) => (
                <th key={column} className="px-4 py-2.5 font-normal">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
        </table>
        <EmptyState
          title="Belum ada data pengguna"
          description="Manajemen pengguna butuh endpoint admin (/admin/users) yang belum ada. Halaman ini disiapkan agar navigasi dan tabel sudah siap diisi."
        />
      </div>
      <p className="mt-3 text-xs text-ink-10">Menunggu API backend: GET/POST /admin/users, GET /admin/users/&#123;id&#125;, PATCH status.</p>
    </div>
  );
}
