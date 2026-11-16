import { useState } from "react";
import { Search } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

const COLUMNS = ["Waktu", "Aktor", "Aksi", "Objek", "Divisi", "IP"];
const ACTION_OPTIONS = [
  { value: "all", label: "Semua aksi" },
  { value: "ENTRI_CREATED", label: "Entri dibuat" },
  { value: "ENTRI_SUBMITTED", label: "Entri diajukan" },
  { value: "ENTRI_APPROVED", label: "Entri disetujui" },
  { value: "ENTRI_REJECTED", label: "Entri ditolak" },
];

/** E8 platform audit & security log. UI-only: the backend has an audit table but no viewer endpoint. */
export default function PlatformAuditPage() {
  const [search, setSearch] = useState("");
  const [action, setAction] = useState("all");

  return (
    <div>
      <PageHeader
        title="Audit & keamanan"
        description="Jejak aksi lintas divisi: siapa mengubah apa dan kapan."
        actions={
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-ink-10" aria-hidden="true" />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Cari aktor atau objek"
              aria-label="Cari log audit"
              className="h-9 w-64 rounded-lg bg-ink-3 pl-8 pr-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
          </div>
        }
      />

      <div className="mb-3 flex items-center gap-2">
        <label htmlFor="audit-action-filter" className="text-xs text-ink-10">
          Aksi
        </label>
        <select
          id="audit-action-filter"
          value={action}
          onChange={(event) => setAction(event.target.value)}
          className="h-9 rounded-lg bg-ink-3 px-3 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
        >
          {ACTION_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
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
          title={search || action !== "all" ? "Tidak ada log yang cocok" : "Belum ada data audit"}
          description="Audit tercatat di backend tetapi belum ada endpoint pembaca. Log akan tampil di sini setelah GET /admin/audit tersedia."
        />
      </div>

      <p className="mt-3 text-xs text-ink-10">
        Menunggu API backend: GET /admin/audit (filter divisi, aktor, aksi, rentang tanggal), GET /admin/security/summary.
      </p>
    </div>
  );
}
