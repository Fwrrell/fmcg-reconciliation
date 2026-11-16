import { useState } from "react";
import { Link } from "react-router-dom";
import { Search, UserPlus } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

const COLUMNS = ["Nama", "Username", "Divisi", "Peran", "Status"];

/** E2 user management list. UI-only until `/admin/users` exists; no rows are fabricated. */
export default function PlatformUsersPage() {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");

  return (
    <div>
      <PageHeader
        title="Pengguna platform"
        description="Daftar akun lintas divisi beserta peran dan statusnya."
        actions={
          <>
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-ink-10" aria-hidden="true" />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Cari nama atau username"
                aria-label="Cari pengguna"
                className="h-9 w-64 rounded-lg bg-ink-3 pl-8 pr-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]"
              />
            </div>
            <Link
              to="/platform/pengguna/baru"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] transition-colors hover:bg-[var(--primary-hover)] focus-ring"
            >
              <UserPlus className="size-4" aria-hidden="true" />
              Buat pengguna
            </Link>
          </>
        }
      />

      <div className="mb-3 flex items-center gap-2">
        <label htmlFor="user-status-filter" className="text-xs text-ink-10">
          Status
        </label>
        <select
          id="user-status-filter"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          className="h-9 rounded-lg bg-ink-3 px-3 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
        >
          <option value="all">Semua status</option>
          <option value="ACTIVE">Aktif</option>
          <option value="INVITED">Diundang</option>
          <option value="SUSPENDED">Ditangguhkan</option>
          <option value="LOCKED">Terkunci</option>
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
          title={search || status !== "all" ? "Tidak ada pengguna yang cocok" : "Belum ada data pengguna"}
          description={
            search || status !== "all"
              ? "Ubah kata kunci atau filter status. Daftar masih kosong karena data dimuat dari API yang belum tersedia."
              : "Manajemen pengguna butuh endpoint admin (/admin/users) yang belum ada. Halaman ini disiapkan agar navigasi dan tabel siap diisi."
          }
        />
      </div>

      <p className="mt-3 text-xs text-ink-10">
        Menunggu API backend: GET/POST /admin/users, GET /admin/users/&#123;id&#125;, PATCH status.
      </p>
    </div>
  );
}
