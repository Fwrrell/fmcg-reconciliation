import { useState } from "react";
import { Link } from "react-router-dom";
import { FileSpreadsheet, Search } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { useAuthStore } from "@/store/useAuthStore";
import { can, roleFor } from "@/lib/permissions";

const COLUMNS = ["Kode", "Nama promo", "Divisi", "Jenis", "Status"];

/** E7 cross-division master promo list. UI-only: no endpoint returns masters across divisions. */
export default function PlatformMasterPromoPage() {
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const role = roleFor(divisions, activeDivisionId);
  const [search, setSearch] = useState("");

  return (
    <div>
      <PageHeader
        title="Master promo lintas divisi"
        description="Semua kode promo dari seluruh divisi. Daftar lintas divisi menunggu endpoint master yang mendukung filter divisi."
        actions={
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-ink-10" aria-hidden="true" />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Cari kode atau nama promo"
              aria-label="Cari master promo lintas divisi"
              className="h-9 w-64 rounded-lg bg-ink-3 pl-8 pr-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
          </div>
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
          title={search ? "Tidak ada promo yang cocok" : "Belum ada data master promo lintas divisi"}
          description="Pencarian master yang ada sekarang dibatasi satu divisi (parameter division_id wajib). Daftar lintas divisi disiapkan untuk endpoint baru."
          action={
            can(role, "master.read") ? (
              <Link
                to="/promo/master"
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] transition-colors hover:bg-ink-2 focus-ring"
              >
                <FileSpreadsheet className="size-4" aria-hidden="true" />
                Buka master promo divisi aktif
              </Link>
            ) : undefined
          }
        />
      </div>

      <p className="mt-3 text-xs text-ink-10">
        Menunggu API backend: GET /promo/master tanpa division_id (atau filter divisi eksplisit untuk superadmin).
      </p>
    </div>
  );
}
