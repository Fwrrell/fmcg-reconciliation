import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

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
            className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
          >
            Buat divisi
          </button>
        }
      />

      <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
        <table className="w-full text-left text-sm">
          <thead className="bg-ink-2 text-xs text-ink-10">
            <tr>
              {["Kode", "Label", "Principal", "Status"].map((column) => (
                <th key={column} className="px-4 py-2.5 font-normal">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
        </table>
        <EmptyState
          title="Belum ada data divisi"
          description="Endpoint daftar divisi (/divisions) belum tersedia. Data divisi yang Anda punya tetap terlihat di pemilih divisi."
        />
      </div>
      <p className="mt-3 text-xs text-ink-10">Menunggu API backend: GET /divisions, POST /divisions, PATCH /divisions/&#123;id&#125;.</p>
    </div>
  );
}
