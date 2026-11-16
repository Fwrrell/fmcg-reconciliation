import { Link } from "react-router-dom";
import {
  BarChart3,
  ClipboardList,
  FileSpreadsheet,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { useAuthStore } from "@/store/useAuthStore";
import { can, roleFor } from "@/lib/permissions";

const ROADMAP = [
  {
    phase: "Tahap 3",
    title: "Realisasi",
    description: "Pencatatan realisasi promo per outlet sebagai dasar claim ke principal.",
  },
  {
    phase: "Tahap 4",
    title: "Claim",
    description: "Pengajuan claim berdasarkan realisasi yang sudah disetujui.",
  },
  {
    phase: "Tahap 5",
    title: "CN",
    description: "Penerbitan dan pelacakan credit note dari principal.",
  },
  {
    phase: "Tahap 6",
    title: "CN terpakai",
    description: "Pemakaian credit note dan perhitungan sisa saldo.",
  },
];

const AVAILABLE: { to: string; label: string; icon: LucideIcon; action: "entri.write" | "monitoring.read" | "master.read" | "approval.read" }[] = [
  { to: "/promo/entri", label: "Entri promo", icon: ClipboardList, action: "entri.write" },
  { to: "/promo/monitoring", label: "Monitoring", icon: BarChart3, action: "monitoring.read" },
  { to: "/promo/master", label: "Master promo", icon: FileSpreadsheet, action: "master.read" },
  { to: "/approval", label: "Antrian approval", icon: ShieldCheck, action: "approval.read" },
];

/** F1 roadmap. Read-only for every role; modules 3–6 are not built, so nothing here pretends to work. */
export default function RoadmapPage() {
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const role = roleFor(divisions, activeDivisionId);
  const available = AVAILABLE.filter((item) => can(role, item.action));

  return (
    <div>
      <PageHeader
        title="Peta jalan"
        description="Rencana modul setelah entri promo dan monitoring. Menu tahap 3–6 sengaja dinonaktifkan sampai modulnya dirilis."
      />

      <div className="grid gap-3 sm:grid-cols-2">
        {ROADMAP.map((item) => (
          <section key={item.phase} className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs text-ink-10">{item.phase}</p>
                <h2 className="mt-0.5 text-base text-ink-12">{item.title}</h2>
              </div>
              <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-ink-3 px-2 py-0.5 text-xs text-ink-11">
                <span className="size-1.5 rounded-full bg-ink-9" aria-hidden="true" />
                Belum tersedia
              </span>
            </div>
            <p className="mt-2 text-sm text-ink-11">{item.description}</p>
          </section>
        ))}
      </div>

      <p className="mt-3 text-xs text-ink-10">
        Modul tahap 3–6 belum punya endpoint backend. Halaman ini hanya penanda rencana, bukan fitur yang sudah berjalan.
      </p>

      {available.length > 0 && (
        <section className="mt-6">
          <h2 className="text-base text-ink-12">Sudah tersedia</h2>
          <p className="mt-1 text-xs text-ink-11">Layar yang sudah memakai data asli dari backend.</p>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            {available.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className="flex items-center gap-3 rounded-xl bg-panel p-4 shadow-[var(--shadow-card)] transition-colors hover:bg-ink-2 focus-ring"
                >
                  <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-ink-3 text-ink-12">
                    <Icon className="size-4" aria-hidden="true" />
                  </span>
                  <span className="min-w-0">
                    <span className="block text-sm text-ink-12">{item.label}</span>
                    <span className="mt-0.5 block text-xs text-ink-11">Buka halaman</span>
                  </span>
                </Link>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}
