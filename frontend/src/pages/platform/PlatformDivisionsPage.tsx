import { useCallback, useEffect, useMemo, useState } from "react";
import { Pencil, Plus, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { listAllDivisions, type DivisionItem } from "@/services/admin";
import { EditDivisionModal } from "@/components/divisions/EditDivisionModal";
import { CreateDivisionModal } from "@/components/divisions/CreateDivisionModal";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  PlatformTable,
  type PlatformColumn,
} from "./platform-ui";

export default function PlatformDivisionsPage() {
  const [divisions, setDivisions] = useState<DivisionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [editingDivision, setEditingDivision] = useState<DivisionItem | null>(null);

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

  const columns = useMemo<PlatformColumn<DivisionItem>[]>(
    () => [
      {
        key: "code",
        header: "Kode",
        cell: (row) => <span className="font-mono text-xs font-semibold">{row.code}</span>,
      },
      { key: "label", header: "Nama Divisi", cell: (row) => row.label },
      { key: "principal", header: "Principal", cell: (row) => row.principal || "–" },
      {
        key: "effective_ppn_rate",
        header: "PPN Efektif",
        numeric: true,
        cell: (row) => (
          <span className="font-mono text-xs">
            {row.effective_ppn_rate ?? 11}%
            {row.ppn_rate_override != null ? " (Override)" : ""}
          </span>
        ),
      },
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
        align: "right",
        cell: (row) => (
          <button
            type="button"
            onClick={() => setEditingDivision(row)}
            className="inline-flex items-center gap-1 rounded-lg border border-neutral-200 bg-white px-2.5 py-1 text-xs font-medium text-neutral-700 hover:bg-neutral-50 hover:text-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-300 dark:hover:bg-neutral-800 cursor-pointer"
          >
            <Pencil className="size-3" />
            Edit
          </button>
        ),
      },
    ],
    []
  );

  return (
    <div>
      <PageHeader
        title="Divisi"
        description="Daftar seluruh divisi operasional PT Pintu Tiga Raharja beserta principal pendukungnya."
        actions={
          <>
            <button
              type="button"
              onClick={() => setIsCreateOpen(true)}
              className={BTN_PRIMARY}
            >
              <Plus className="size-4" aria-hidden="true" />
              Tambah Divisi
            </button>
            <button
              type="button"
              onClick={() => void loadData()}
              className={BTN_SECONDARY}
              title="Muat ulang"
            >
              <RefreshCw className="size-4" aria-hidden="true" />
              Muat ulang
            </button>
          </>
        }
      />

      <PlatformTable
        columns={columns}
        rowKey={(row) => row.id}
        state={
          loading
            ? { kind: "loading" }
            : error
            ? { kind: "error", message: error, onRetry: () => void loadData() }
            : { kind: "ready", rows: divisions }
        }
      />

      {/* Create Division Modal */}
      <CreateDivisionModal
        open={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        onSuccess={loadData}
      />

      {/* Edit Division Modal */}
      <EditDivisionModal
        open={Boolean(editingDivision)}
        division={editingDivision}
        onClose={() => setEditingDivision(null)}
        onSuccess={loadData}
      />
    </div>
  );
}
