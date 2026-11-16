import { Link } from "react-router-dom";
import { Activity, Building2, ChevronRight, Map, Users } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { useAuthStore } from "@/store/useAuthStore";

const ROLE_LABEL: Record<string, string> = {
  DIVISION_ADMIN: "Admin divisi",
  APPROVER: "Approver",
  FINANCE_STAFF: "Staff accounting",
  AUDITOR: "Auditor",
};

const TILES = [
  { key: "division", label: "Divisi yang Anda akses" },
  { key: "users", label: "Pengguna aktif" },
  { key: "entries", label: "Entri bulan ini" },
  { key: "pending", label: "Menunggu approval" },
] as const;

const SHORTCUTS = [
  { to: "/platform/pengguna", label: "Pengguna", description: "Akun dan peran lintas divisi.", icon: Users },
  { to: "/platform/divisi", label: "Divisi", description: "Daftar divisi dan principal.", icon: Building2 },
  { to: "/platform/status", label: "Status sistem", description: "Cek koneksi backend.", icon: Activity },
  { to: "/rencana", label: "Peta jalan", description: "Modul tahap 3–6.", icon: Map },
];

/** E1 platform dashboard. Only data the client really has is shown; the rest waits for a summary endpoint. */
export default function PlatformDashboardPage() {
  const user = useAuthStore((state) => state.user);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);

  return (
    <div>
      <PageHeader
        title="Dasbor platform"
        description={`Ringkasan lintas divisi untuk superadmin. Masuk sebagai ${user?.full_name || user?.username || "pengguna"}.`}
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {TILES.map((tile) => (
          <div key={tile.key} className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
            <p className="text-xs text-ink-10">{tile.label}</p>
            <p className="tabular mt-1 text-2xl text-ink-12">
              {tile.key === "division" ? divisions.length : "—"}
            </p>
          </div>
        ))}
      </div>
      <p className="mt-3 text-xs text-ink-10">
        Angka pengguna, entri, dan approval menunggu API ringkasan backend: GET /admin/summary.
      </p>

      <div className="mt-6 grid gap-3 lg:grid-cols-2">
        <section className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-base text-ink-12">Akses cepat</h2>
          <ul className="mt-2 divide-y divide-[var(--line)]">
            {SHORTCUTS.map((shortcut) => {
              const Icon = shortcut.icon;
              return (
                <li key={shortcut.to}>
                  <Link
                    to={shortcut.to}
                    className="flex items-center gap-3 py-2.5 transition-colors hover:text-ink-12 focus-ring"
                  >
                    <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-ink-3 text-ink-12">
                      <Icon className="size-4" aria-hidden="true" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm text-ink-12">{shortcut.label}</span>
                      <span className="mt-0.5 block text-xs text-ink-11">{shortcut.description}</span>
                    </span>
                    <ChevronRight className="size-4 shrink-0 text-ink-10" aria-hidden="true" />
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>

        <section className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-base text-ink-12">Divisi Anda</h2>
          {divisions.length === 0 ? (
            <div className="mt-2 rounded-lg bg-ink-2 px-4 py-8 text-center">
              <p className="text-sm text-ink-12">Belum ada divisi pada akun ini</p>
              <p className="mt-1 text-xs text-ink-11">Divisi berasal dari keanggotaan akun. Hubungi admin bila seharusnya ada.</p>
            </div>
          ) : (
            <ul className="mt-2 divide-y divide-[var(--line)]">
              {divisions.map((division) => (
                <li key={division.id} className="flex items-center justify-between gap-3 py-2.5">
                  <span className="min-w-0">
                    <span className="block truncate text-sm text-ink-12">{division.label}</span>
                    <span className="mt-0.5 block text-xs text-ink-10">{division.code}</span>
                  </span>
                  <span className="shrink-0 text-xs text-ink-11">{ROLE_LABEL[division.role] ?? division.role}</span>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-2 text-xs text-ink-10">
            Divisi aktif: {divisions.find((division) => division.id === activeDivisionId)?.label ?? "belum dipilih"}.
          </p>
        </section>
      </div>
    </div>
  );
}
