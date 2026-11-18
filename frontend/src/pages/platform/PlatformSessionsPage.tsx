import { useCallback, useEffect, useState } from "react";
import { RefreshCw, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { listPlatformSessions, revokeSession, type SessionItem } from "@/services/admin";
import {
  BTN_SECONDARY,
  PlatformTable,
  type PlatformColumn,
} from "./platform-ui";

export default function PlatformSessionsPage() {
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [revokingId, setRevokingId] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listPlatformSessions();
      setSessions(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat daftar sesi.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleRevoke = async (id: string) => {
    setRevokingId(id);
    try {
      await revokeSession(id);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mencabut sesi.");
    } finally {
      setRevokingId(null);
    }
  };

  const columns: PlatformColumn<SessionItem>[] = [
    {
      key: "user",
      header: "Pengguna",
      cell: (row) => <span className="font-medium text-ink-12">{row.user_name}</span>,
    },
    {
      key: "device",
      header: "Perangkat / User Agent",
      cell: (row) => (
        <span className="block max-w-[260px] truncate text-xs text-ink-11" title={row.user_agent}>
          {row.user_agent || "–"}
        </span>
      ),
    },
    {
      key: "ip",
      header: "Alamat IP",
      numeric: true,
      cell: (row) => <span className="font-mono text-xs text-ink-11">{row.ip}</span>,
    },
    {
      key: "started",
      header: "Dibuat",
      numeric: true,
      cell: (row) => (
        <span className="text-xs text-ink-10">
          {row.created_at ? new Date(row.created_at).toLocaleString("id-ID") : "–"}
        </span>
      ),
    },
    {
      key: "status",
      header: "Status Sesi",
      cell: (row) => (
        <span
          className={`inline-flex rounded px-2 py-0.5 text-xs font-medium ${
            row.is_active
              ? "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]"
              : "bg-ink-3 text-ink-10"
          }`}
        >
          {row.is_active ? "Aktif" : "Dicabut"}
        </span>
      ),
    },
    {
      key: "action",
      header: "Aksi",
      cell: (row) =>
        row.is_active ? (
          <button
            type="button"
            onClick={() => void handleRevoke(row.id)}
            disabled={revokingId === row.id}
            className="inline-flex items-center gap-1 text-xs text-[var(--status-rejected-text)] hover:underline disabled:opacity-50"
            title="Cabut sesi ini"
          >
            <Trash2 className="size-3.5" />
            Cabut
          </button>
        ) : (
          <span className="text-xs text-ink-10">–</span>
        ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Sesi aktif"
        description="Sesi login yang sedang berjalan lintas pengguna dan perangkat. Superadmin dapat mencabut sesi jika terindikasi mencurigakan."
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
        columns={columns}
        rowKey={(row) => row.id}
        state={
          loading
            ? { kind: "loading" }
            : error
            ? { kind: "error", message: error, onRetry: () => void loadData() }
            : { kind: "ready", rows: sessions }
        }
      />
    </div>
  );
}
