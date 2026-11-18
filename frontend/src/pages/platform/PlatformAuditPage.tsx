import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { listAuditEvents, type AuditEventItem } from "@/services/admin";
import { getPromoAuditEvents, type PromoAuditRow } from "@/services/promo";
import {
  BTN_SECONDARY,
  PlatformTable,
  type PlatformColumn,
} from "./platform-ui";

const AUTH_COLUMNS: PlatformColumn<AuditEventItem>[] = [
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
      <span
        className="block max-w-[240px] truncate font-mono text-xs text-ink-10"
        title={JSON.stringify(row.detail)}
      >
        {Object.keys(row.detail || {}).length > 0 ? JSON.stringify(row.detail) : "–"}
      </span>
    ),
  },
];

const PROMO_COLUMNS: PlatformColumn<PromoAuditRow>[] = [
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
    cell: (row) => <span className="font-medium text-ink-12">{row.actor || "Sistem"}</span>,
  },
  {
    key: "division",
    header: "Divisi",
    cell: (row) => <span className="text-xs text-ink-11">{row.division || "–"}</span>,
  },
  {
    key: "entity",
    header: "Entitas",
    cell: (row) => (
      <span className="inline-flex rounded bg-ink-3 px-2 py-0.5 font-mono text-xs text-ink-11">
        {row.entity}
      </span>
    ),
  },
  {
    key: "action",
    header: "Aksi",
    cell: (row) => {
      let color = "bg-ink-3 text-ink-12";
      if (row.action === "APPROVE" || row.action === "POST") {
        color = "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]";
      } else if (row.action === "REJECT") {
        color = "bg-[var(--status-rejected-tint)] text-[var(--status-rejected-text)]";
      } else if (row.action === "SUBMIT") {
        color = "bg-primary/10 text-primary";
      }
      return (
        <span className={`inline-flex rounded px-2 py-0.5 text-xs font-semibold ${color}`}>
          {row.action}
        </span>
      );
    },
  },
  {
    key: "new_value",
    header: "Perubahan / Detail",
    cell: (row) => {
      if (row.field && (row.old_value || row.new_value)) {
        return (
          <span className="font-mono text-xs text-ink-11">
            <span className="font-medium text-ink-12">{row.field}</span>:{" "}
            {row.old_value ?? "null"} → {row.new_value ?? "null"}
          </span>
        );
      }
      if (row.new_value) {
        return (
          <span
            className="block max-w-[280px] truncate font-mono text-xs text-ink-11"
            title={row.new_value}
          >
            {row.new_value}
          </span>
        );
      }
      return <span className="font-mono text-xs text-ink-8">–</span>;
    },
  },
];

type AuditTab = "auth" | "promo";

export default function PlatformAuditPage() {
  const [activeTab, setActiveTab] = useState<AuditTab>("auth");
  const [authEvents, setAuthEvents] = useState<AuditEventItem[]>([]);
  const [promoEvents, setPromoEvents] = useState<PromoAuditRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      if (activeTab === "auth") {
        const res = await listAuditEvents({ page: 1, size: 50 });
        setAuthEvents(res.data);
      } else {
        const res = await getPromoAuditEvents({ page: 1, size: 50 });
        setPromoEvents(res.data);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat log audit.");
    } finally {
      setLoading(false);
    }
  }, [activeTab]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <div className="space-y-4">
      <PageHeader
        title="Audit & keamanan"
        description="Jejak autentikasi pengguna dan mutasi data promo/klaim lintas divisi untuk kepatuhan tata kelola."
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

      {/* Tab Switcher */}
      <div className="flex items-center gap-1.5 rounded-lg border border-line bg-ink-2 p-1 w-fit">
        <button
          type="button"
          onClick={() => setActiveTab("auth")}
          className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
            activeTab === "auth"
              ? "bg-panel text-ink-12 shadow-xs"
              : "text-ink-10 hover:text-ink-12"
          }`}
        >
          Audit Sesi & Login ({authEvents.length > 0 && activeTab === "auth" ? authEvents.length : "Auth"})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("promo")}
          className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
            activeTab === "promo"
              ? "bg-panel text-ink-12 shadow-xs"
              : "text-ink-10 hover:text-ink-12"
          }`}
        >
          Audit Data Promo & Klaim ({promoEvents.length > 0 && activeTab === "promo" ? promoEvents.length : "Promo"})
        </button>
      </div>

      {activeTab === "auth" ? (
        <PlatformTable
          columns={AUTH_COLUMNS}
          rowKey={(row) => String(row.id)}
          state={
            loading
              ? { kind: "loading" }
              : error
              ? { kind: "error", message: error, onRetry: () => void loadData() }
              : { kind: "ready", rows: authEvents }
          }
        />
      ) : (
        <PlatformTable
          columns={PROMO_COLUMNS}
          rowKey={(row) => String(row.id)}
          state={
            loading
              ? { kind: "loading" }
              : error
              ? { kind: "error", message: error, onRetry: () => void loadData() }
              : { kind: "ready", rows: promoEvents }
          }
        />
      )}
    </div>
  );
}
