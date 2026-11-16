import { Link } from "react-router-dom";
import { UserPlus } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

export default function TeamPage() {
  return (
    <div>
      <PageHeader
        title="Tim & akses"
        description="Anggota dan peran di divisi aktif. Data anggota menunggu endpoint manajemen tim."
        actions={
          <Link
            to="/tim/undang"
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] transition-colors hover:bg-[var(--primary-hover)] focus-ring"
          >
            <UserPlus className="size-4" />
            Undang anggota
          </Link>
        }
      />

      <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
        <table className="w-full text-left text-sm">
          <thead className="bg-ink-2 text-xs text-ink-10">
            <tr>
              {["Nama", "Username", "Peran", "Status", "Aksi"].map((column) => (
                <th key={column} className="whitespace-nowrap px-4 py-2.5 font-normal">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
        </table>
        <EmptyState
          title="Data anggota belum tersedia"
          description="Endpoint daftar anggota divisi belum ada. Setelah tersedia, tabel ini menampilkan nama, username, peran, dan status keanggotaan."
          action={
            <Link to="/tim/undang" className="inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring">
              Buka form undangan
            </Link>
          }
        />
      </div>

      <p className="mt-3 text-xs text-ink-10">Menunggu API backend: GET /divisi/&#123;id&#125;/anggota, PATCH /divisi/&#123;id&#125;/anggota/&#123;user&#125;.</p>
    </div>
  );
}
