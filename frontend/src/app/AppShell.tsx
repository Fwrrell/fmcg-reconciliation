import { useMemo } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowLeftRight,
  BarChart3,
  Bell,
  Building2,
  ClipboardList,
  Cpu,
  Download,
  FileSpreadsheet,
  Gauge,
  History,
  LayoutDashboard,
  LogOut,
  Map,
  MonitorSmartphone,
  Settings,
  ShieldCheck,
  User,
  Users,
} from "lucide-react";
import { Sidebar, type SidebarSection } from "@/components/easyui/sidebar";
import CommandPalette, { CommandPaletteTrigger } from "@/components/command-palette/CommandPalette";
import { NotificationBell } from "@/components/notifications/NotificationBell";
import DivisionModal from "@/components/DivisionModal";
import EntriPromoModal from "@/components/EntriPromoModal";
import { logout } from "@/services/api";
import { useAuthStore } from "@/store/useAuthStore";
import { can, roleFor } from "@/lib/permissions";

const ROLE_LABEL: Record<string, string> = {
  DIVISION_ADMIN: "Admin divisi",
  APPROVER: "Approver",
  FINANCE_STAFF: "Staff accounting",
  AUDITOR: "Auditor",
  NONE: "-",
};

type NavItem = { id: string; label: string; path: string; icon: React.ReactNode; show: boolean };

export default function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();

  const user = useAuthStore((state) => state.user);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const mustChangePassword = useAuthStore((state) => state.mustChangePassword);
  const openDivisionModal = useAuthStore((state) => state.openDivisionModal);

  const activeDivision = divisions.find((division) => division.id === activeDivisionId);
  const role = roleFor(divisions, activeDivisionId);

  const items = useMemo<NavItem[]>(
    () => [
      { id: "dashboard", label: "Dasbor", path: "/", icon: <LayoutDashboard className="size-4" />, show: true },
      { id: "entri", label: "Entri Promo", path: "/promo/entri", icon: <ClipboardList className="size-4" />, show: can(role, "entri.write") },
      { id: "jobs", label: "Riwayat Scan", path: "/promo/jobs", icon: <History className="size-4" />, show: can(role, "entri.write") },
      { id: "monitoring", label: "Monitoring", path: "/promo/monitoring", icon: <BarChart3 className="size-4" />, show: can(role, "monitoring.read") },
      { id: "laporan", label: "Laporan", path: "/laporan", icon: <Download className="size-4" />, show: can(role, "monitoring.read") },
      { id: "master", label: "Master Promo", path: "/promo/master", icon: <FileSpreadsheet className="size-4" />, show: can(role, "master.read") },
      { id: "approval", label: "Antrian Approval", path: "/approval", icon: <ShieldCheck className="size-4" />, show: can(role, "approval.read") },
      { id: "supervisor", label: "Dasbor Supervisor", path: "/admin-divisi", icon: <Gauge className="size-4" />, show: can(role, "approval.read") },
      { id: "tim", label: "Tim & Akses", path: "/tim", icon: <Users className="size-4" />, show: can(role, "team.read") },
      { id: "divisi-setting", label: "Pengaturan Divisi", path: "/tim/divisi", icon: <Settings className="size-4" />, show: can(role, "team.write") },
      { id: "audit-divisi", label: "Audit Divisi", path: "/audit", icon: <ShieldCheck className="size-4" />, show: can(role, "audit.read") },
      { id: "platform-dashboard", label: "Dasbor platform", path: "/platform", icon: <LayoutDashboard className="size-4" />, show: can(role, "platform.read") },
      { id: "pengguna", label: "Pengguna", path: "/platform/pengguna", icon: <Users className="size-4" />, show: can(role, "platform.read") },
      { id: "divisi", label: "Divisi", path: "/platform/divisi", icon: <Building2 className="size-4" />, show: can(role, "platform.read") },
      { id: "platform-master", label: "Master promo global", path: "/platform/master-promo", icon: <FileSpreadsheet className="size-4" />, show: can(role, "platform.read") },
      { id: "platform-audit", label: "Audit & keamanan", path: "/platform/audit", icon: <ShieldCheck className="size-4" />, show: can(role, "platform.read") },
      { id: "platform-sesi", label: "Sesi aktif", path: "/platform/sesi", icon: <MonitorSmartphone className="size-4" />, show: can(role, "platform.read") },
      { id: "platform-pengaturan", label: "Pengaturan platform", path: "/platform/pengaturan", icon: <Settings className="size-4" />, show: can(role, "platform.read") },
      { id: "platform-jobs", label: "Job & worker", path: "/platform/jobs", icon: <Cpu className="size-4" />, show: can(role, "platform.read") },
      { id: "platform-status", label: "Status sistem", path: "/platform/status", icon: <Activity className="size-4" />, show: can(role, "platform.read") },
      { id: "notifikasi", label: "Notifikasi", path: "/notifikasi", icon: <Bell className="size-4" />, show: true },
      { id: "rencana", label: "Peta jalan", path: "/rencana", icon: <Map className="size-4" />, show: true },
      { id: "profil", label: "Profil", path: "/profil", icon: <User className="size-4" />, show: true },
    ],
    [role]
  );

  const sections = useMemo<SidebarSection[]>(() => {
    const visible = items.filter((item) => item.show);
    return [
      {
        items: visible.map((item) => ({ id: item.id, label: item.label, icon: item.icon })),
      },
    ];
  }, [items]);

  const activeId =
    items
      .filter((item) => item.path !== "/" && location.pathname.startsWith(item.path))
      .sort((a, b) => b.path.length - a.path.length)[0]?.id ?? "dashboard";

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="flex min-h-dvh bg-ground text-ink-12">
      <Sidebar
        sections={sections}
        activeId={activeId}
        onActiveChange={(id) => {
          const target = items.find((item) => item.id === id);
          if (target) navigate(target.path);
        }}
        header={<span className="block truncate text-sm text-ink-12">SIAK Promo</span>}
        footer={
          <span className="block truncate text-xs text-ink-10">
            {user?.full_name || user?.username || "Pengguna"}
          </span>
        }
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-[52px] items-center justify-between gap-3 border-b border-line bg-panel px-4 sm:px-6">
          <div className="min-w-0">
            <p className="truncate text-sm text-ink-12">
              {activeDivision?.label ?? "Belum ada divisi"}
              <span className="ml-2 text-xs text-ink-10">{ROLE_LABEL[role] ?? role}</span>
            </p>
          </div>

          <div className="flex items-center gap-2">
            <CommandPaletteTrigger />
            <NotificationBell />
            <button
              type="button"
              onClick={openDivisionModal}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-panel px-3 text-xs text-ink-11 shadow-[var(--shadow-button)] transition-colors hover:text-ink-12 focus-ring"
            >
              <ArrowLeftRight className="size-3.5" />
              Ganti divisi
            </button>
            <button
              type="button"
              onClick={() => void handleLogout()}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs text-ink-11 transition-colors hover:bg-ink-3 hover:text-ink-12 focus-ring"
            >
              <LogOut className="size-3.5" />
              Keluar
            </button>
          </div>
        </header>

        {mustChangePassword && (
          <div className="border-b border-line bg-[var(--status-review-tint)] px-4 py-2 text-xs text-[var(--status-review-text)] sm:px-6">
            Password Anda perlu diganti. Hubungi admin divisi untuk reset password.
          </div>
        )}

        <main className="mx-auto w-full max-w-[1200px] px-4 py-6 sm:px-6">
          <Outlet />
        </main>
      </div>

      <CommandPalette />
      <DivisionModal />
      <EntriPromoModal />
    </div>
  );
}
