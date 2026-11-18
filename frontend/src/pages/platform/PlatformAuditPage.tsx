import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { listAuditEvents, type AuditEventItem } from "@/services/admin";
import {
  BTN_SECONDARY,
  PlatformTable,
  type PlatformColumn,
} from "./platform-ui";

const COLUMNS: PlatformColumn<AuditEventItem>[] = [
  {
    key: "ts",
    header: "Waktu (UTC/WIB)",
    numeric: true,
    cell: (row) => (
      <span className="font-mono text-xs text-ink-11">
        {row.ts ? new Date(row.ts).toLocaleString("id-ID") : "–"}
      </span>
    ),
  },
  {
    key: "actor",
    header: "Aktor / User",
    cell: (row) => <span className="font-medium text-ink-12">{row.actor}</span>,
  },
  {
    key: "event_type",
    header: "Tipe Aksi",
    cell: (row) => (
      <span className="inline-flex rounded bg-ink-3 px-2 py-0.5 font-mono text-xs text-ink-12">
        {row.event_type}
      </span>
    ),
  },
  {
    key: "outcome",
    header: "Hasil",
    cell: (row) => (
      <span
        className={`inline-flex rounded px-2 py-0.5 text-xs font-medium ${
          row.outcome === "SUCCESS"
            ? "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]"
            : "bg-[var(--status-rejected-tint)] text-[var(--status-rejected-text)]"
        }`}
      >
        {row.outcome}
      </span>
    ),
  },
  {
    key: "ip",
    header: "Alamat IP",
    numeric: true,
    cell: (row) => <span className="font-mono text-xs text-ink-10">{row.ip}</span>,
  },
  {
    key: "detail",
    header: "Detail",
    cell: (row) => (
      <span className="font-mono text-xs text-ink-10 truncate max-w-[200px] block" title={JSON.stringify(row.detail)}>
        {Object.keys(row.detail || {}).length > 0 ? JSON.stringify(row.detail) : "–"}
      </span>
    ),
  },
];

export default function PlatformAuditPage() {
  const [events, setEvents] = useState<AuditEventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listAuditEvents({ page: 1, size: 50 });
      setEvents(res.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat log audit.");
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
        title="Audit & keamanan"
        description="Jejak autentikasi dan aksi pengguna lintas divisi: rekaman login, perubahan status, dan penciptaan akun."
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
        rowKey={(row) => String(row.id)}
        state={
          loading
            ? { kind: "loading" }
            : error
            ? { kind: "error", message: error, onRetry: () => void loadData() }
            : { kind: "ready", rows: events }
        }
      />
    </div>
  );
}
