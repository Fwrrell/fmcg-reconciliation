import { Plus } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

const COLUMNS = ["Kode", "Label", "Principal", "Status"];

/** E5 division management list. UI-only: no `/divisions` endpoint, no fabricated rows. */
export default function PlatformDivisionsPage() {
  return (
    <div>
      <PageHeader
        title="Divisi"
        description="Daftar divisi platform, status aktif, dan principal."
        actions={
          <button
            type="button"
            disabled
            title="Menunggu API backend"
            aria-label="Buat divisi (menunggu API backend)"
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
          >
            <Plus className="size-4" aria-hidden="true" />
            Buat divisi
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
          title="Belum ada data divisi"
          description="Endpoint daftar divisi (/divisions) belum tersedia. Divisi yang menjadi keanggotaan akun Anda tetap terlihat di pemilih divisi."
        />
      </div>

      <p className="mt-3 text-xs text-ink-10">
        Menunggu API backend: GET /divisions, POST /divisions, GET/PATCH /divisions/&#123;id&#125;.
      </p>
    </div>
  );
}
