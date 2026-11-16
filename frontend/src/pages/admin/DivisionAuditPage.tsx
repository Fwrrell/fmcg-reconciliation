import { PageHeader } from "@/components/common/PageHeader";
import { AuditLogTable } from "@/components/audit/AuditLogTable";
import { useAuthStore } from "@/store/useAuthStore";

export default function DivisionAuditPage() {
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const activeDivision = divisions.find((division) => division.id === activeDivisionId);

  return (
    <div>
      <PageHeader
        title="Audit divisi"
        description={`Riwayat aktivitas di divisi ${activeDivision?.label ?? "-"}. Halaman ini read-only.`}
        actions={
          <>
            <select
              disabled
              title="Menunggu API backend"
              aria-label="Filter aksi audit"
              className="h-9 rounded-lg bg-ink-3 px-3 text-sm text-ink-12 disabled:opacity-60"
              defaultValue=""
            >
              <option value="">Semua aksi</option>
            </select>
            <button type="button" disabled title="Menunggu API backend" className="inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] disabled:opacity-60">
              Export CSV
            </button>
          </>
        }
      />

      <AuditLogTable note="Endpoint audit log divisi belum tersedia. Tidak ada tombol edit atau hapus di halaman ini karena audit bersifat read-only." />

      <p className="mt-3 text-xs text-ink-10">Menunggu API backend: GET /audit?division_id=…, GET /audit/export.csv.</p>
    </div>
  );
}
