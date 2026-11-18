import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Pencil, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { listAllDivisions, type DivisionItem } from "@/services/admin";
import {
  BTN_SECONDARY,
  PlatformTable,
  type PlatformColumn,
} from "./platform-ui";

const COLUMNS: PlatformColumn<DivisionItem>[] = [
  { key: "code", header: "Kode", cell: (row) => <span className="font-mono text-xs font-semibold">{row.code}</span> },
  { key: "label", header: "Nama Divisi", cell: (row) => row.label },
  { key: "principal", header: "Principal", cell: (row) => row.principal || "–" },
  { key: "sort_order", header: "Urutan", numeric: true, cell: (row) => row.sort_order },
  {
    key: "status",
    header: "Status",
    cell: (row) => (
      <span
        className={`inline-flex rounded px-2 py-0.5 text-xs font-medium ${
          row.is_active
            ? "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]"
            : "bg-ink-3 text-ink-10"
        }`}
      >
        {row.is_active ? "Aktif" : "Non-aktif"}
      </span>
    ),
  },
  {
    key: "actions",
    header: "Aksi",
    cell: (row) => (
      <Link
        to={`/platform/divisi/${row.id}`}
        className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs font-medium text-ink-11 hover:bg-ink-3 hover:text-ink-12"
      >
        <Pencil className="size-3" />
        Edit
      </Link>
    ),
  },
];

export default function PlatformDivisionsPage() {
  const [divisions, setDivisions] = useState<DivisionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listAllDivisions();
      setDivisions(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat divisi.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <div>
      <PageHeader
        title="Divisi"
        description="Daftar seluruh divisi operasional PT Pintu Tiga Raharja beserta principal pendukungnya."
        actions={
          <button
            type="button"
            onClick={() => void loadData()}
            className={BTN_SECONDARY}
            title="Muat ulang"
          >
            <RefreshCw className="size-4" aria-hidden="true" />
            Muat ulang
          </button>
        }
      />

      <PlatformTable
        columns={COLUMNS}
        rowKey={(row) => row.id}
        state={
          loading
            ? { kind: "loading" }
            : error
            ? { kind: "error", message: error, onRetry: () => void loadData() }
            : { kind: "ready", rows: divisions }
        }
      />
    </div>
  );
}
