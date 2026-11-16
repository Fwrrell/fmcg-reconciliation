import { EmptyState } from "@/components/common/EmptyState";

export const AUDIT_COLUMNS = ["Waktu", "Aktor", "Aksi", "Objek", "Keterangan"];

export function AuditLogTable({ note }: { note?: string }) {
  return (
    <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
      <table className="w-full text-left text-sm">
        <thead className="bg-ink-2 text-xs text-ink-10">
          <tr>
            {AUDIT_COLUMNS.map((column) => (
              <th key={column} className="whitespace-nowrap px-4 py-2.5 font-normal">
                {column}
              </th>
            ))}
          </tr>
        </thead>
      </table>
      <EmptyState
        title="Belum ada catatan audit"
        description={note ?? "Endpoint audit log belum tersedia di backend. Tabel ini siap dipakai setelah data tersedia."}
      />
    </div>
  );
}
