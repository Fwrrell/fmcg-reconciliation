import { Link } from "react-router-dom";
import { Building2, ChevronRight, Users } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { useAuthStore } from "@/store/useAuthStore";
import { EndpointCode, EndpointNote } from "./platform-ui";

const ROLE_LABEL: Record<string, string> = {
  DIVISION_ADMIN: "Admin divisi",
  APPROVER: "Approver",
  FINANCE_STAFF: "Staff accounting",
  AUDITOR: "Auditor",
};

const SHORTCUTS = [
  {
    to: "/platform/pengguna",
    label: "Pengguna",
    description: "Akun dan peran lintas divisi.",
    icon: Users,
  },
  {
    to: "/platform/divisi",
    label: "Divisi",
    description: "Daftar divisi dan principal.",
    icon: Building2,
  },
];

/**
 * E1 platform dashboard. Only data the client really has is shown: the account's
 * own divisions. Everything else is an honest dash with the endpoint it waits for.
 */
export default function PlatformDashboardPage() {
  const user = useAuthStore((state) => state.user);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const activeDivision = divisions.find(
    (division) => division.id === activeDivisionId,
  );

  const tiles = [
    {
      key: "division",
      label: "Divisi yang Anda akses",
      value: String(divisions.length),
    },
    { key: "users", label: "Pengguna aktif", value: "—" },
    { key: "entries", label: "Entri bulan ini", value: "—" },
    { key: "pending", label: "Menunggu approval", value: "—" },
  ];

  return (
    <div>
      <PageHeader
        title="Dasbor platform"
        description={`Ringkasan lintas divisi untuk superadmin. Masuk sebagai ${user?.full_name || user?.username || "pengguna"}.`}
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {tiles.map((tile) => (
          <div
            key={tile.key}
            className="rounded-xl border border-line bg-panel p-4"
          >
            <p className="text-xs text-ink-10">{tile.label}</p>
            <p className="tabular mt-1 text-2xl text-ink-12">{tile.value}</p>
          </div>
        ))}
      </div>
      <p className="mt-3 text-xs text-ink-10">
        Angka pengguna, entri, dan approval menunggu API ringkasan backend:{" "}
        <EndpointCode>GET /admin/summary</EndpointCode>.
      </p>

      <div className="mt-6 grid gap-3 lg:grid-cols-2">
        <section className="rounded-xl border border-line bg-panel p-4">
          <h2 className="text-base text-ink-12">Akses cepat</h2>
          <ul className="mt-2 divide-y-[0.5px] divide-line">
            {SHORTCUTS.map((shortcut) => {
              const Icon = shortcut.icon;
              return (
                <li key={shortcut.to}>
                  <Link
                    to={shortcut.to}
                    className="flex items-center gap-3 rounded-lg py-2.5 transition-colors hover:text-ink-12 focus-ring"
                  >
                    <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-ink-3 text-ink-12">
                      <Icon className="size-4" aria-hidden="true" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm text-ink-12">
                        {shortcut.label}
                      </span>
                      <span className="mt-0.5 block text-xs text-ink-11">
                        {shortcut.description}
                      </span>
                    </span>
                    <ChevronRight
                      className="size-4 shrink-0 text-ink-10"
                      aria-hidden="true"
                    />
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>

        <section className="rounded-xl border border-line bg-panel p-4">
          <h2 className="text-base text-ink-12">Divisi Anda</h2>
          {divisions.length === 0 ? (
            <div className="mt-2 rounded-lg bg-ink-2 px-4 py-8 text-center">
              <p className="text-sm text-ink-12">
                Belum ada divisi pada akun ini
              </p>
              <p className="mt-1 text-xs text-ink-11">
                Divisi berasal dari keanggotaan akun. Hubungi admin bila
                seharusnya ada.
              </p>
            </div>
          ) : (
            <ul className="mt-2 divide-y-[0.5px] divide-line">
              {divisions.map((division) => (
                <li
                  key={division.id}
                  className="flex h-[var(--row-h)] items-center justify-between gap-3"
                >
                  <span className="min-w-0">
                    <span className="block truncate text-sm text-ink-12">
                      {division.label}
                    </span>
                  </span>
                  <span className="shrink-0 text-xs text-ink-11">
                    {ROLE_LABEL[division.role] ?? division.role}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-2 text-xs text-ink-10">
            Divisi aktif: {activeDivision?.label ?? "belum dipilih"}.
          </p>
        </section>
      </div>

      <EndpointNote>
        Menunggu API backend: <EndpointCode>GET /admin/summary</EndpointCode>{" "}
        untuk angka lintas divisi, <EndpointCode>GET /admin/audit</EndpointCode>{" "}
        untuk aktivitas terbaru.
      </EndpointNote>
    </div>
  );
}
