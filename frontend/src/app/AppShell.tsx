import { useEffect, useMemo, useRef, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  ArrowLeftRight,
  Building2,
  ChevronDown,
  ClipboardList,
  Clock,
  CreditCard,
  Download,
  FileCheck2,
  FileSpreadsheet,
  Gauge,
  Layers,
  LayoutDashboard,
  LogOut,
  MonitorSmartphone,
  Percent,
  Receipt,
  ShieldCheck,
  TrendingUp,
  User,
  Users,
} from "lucide-react";
import { Sidebar, type SidebarItem, type SidebarSection } from "@/components/easyui/sidebar";
import CommandPalette, { CommandPaletteTrigger } from "@/components/command-palette/CommandPalette";
import DivisionModal from "@/components/DivisionModal";
import EntriPromoModal from "@/components/EntriPromoModal";
import { logout } from "@/services/api";
import { useAuthStore } from "@/store/useAuthStore";
import { can, roleFor, ROLE_LABEL } from "@/lib/permissions";

type NavItem = {
  id: string;
  label: string;
  path?: string;
  icon: React.ReactNode;
  children?: { id: string; label: string }[];
  show: boolean;
};

export default function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();

  const user = useAuthStore((state) => state.user);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const mustChangePassword = useAuthStore((state) => state.mustChangePassword);
  const isAdmin = useAuthStore((state) => state.isAdmin);
  const openDivisionModal = useAuthStore((state) => state.openDivisionModal);

  const activeDivision = divisions.find((division) => division.id === activeDivisionId);
  const role = roleFor(divisions, activeDivisionId);

  // Profile avatar dropdown state
  const [profileOpen, setProfileOpen] = useState(false);
  const profileMenuRef = useRef<HTMLDivElement>(null);

  // Close profile dropdown on click outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (profileMenuRef.current && !profileMenuRef.current.contains(event.target as Node)) {
        setProfileOpen(false);
      }
    }
    if (profileOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [profileOpen]);

  // Grouped navigation sections
  const sections = useMemo<SidebarSection[]>(() => {
    const klaimItems: NavItem[] = [
      { id: "dashboard", label: "Dashboard", path: "/", icon: <LayoutDashboard className="size-4" />, show: true },
      { id: "entri", label: "Entri Promo", path: "/promo/entri", icon: <ClipboardList className="size-4" />, show: can(role, "entri.write") },
      { id: "realisasi", label: "Realisasi Promo", path: "/realisasi", icon: <Layers className="size-4" />, show: can(role, "monitoring.read") },
      { id: "claim", label: "Klaim Principal", path: "/claim", icon: <Receipt className="size-4" />, show: can(role, "monitoring.read") },
      {
        id: "pembayaran-klaim",
        label: "Pembayaran Klaim",
        icon: <CreditCard className="size-4" />,
        children: [
          { id: "pembayaran-cn", label: "Pembayaran CN" },
          { id: "pembayaran-tf", label: "Pembayaran TF" },
        ],
        show: can(role, "cn.read"),
      },
      { id: "cn-terpakai", label: "CN Terpakai", path: "/cn-terpakai", icon: <FileCheck2 className="size-4" />, show: can(role, "cn.read") },
      { id: "rekap-program", label: "Rekap Program", path: "/rekap/program", icon: <TrendingUp className="size-4" />, show: can(role, "monitoring.read") },
      { id: "rekap-aging", label: "Rekap Aging", path: "/rekap/aging", icon: <Clock className="size-4" />, show: can(role, "monitoring.read") },
      { id: "master", label: "Master Promo", path: "/promo/master", icon: <FileSpreadsheet className="size-4" />, show: can(role, "master.read") },
      { id: "laporan", label: "Laporan", path: "/laporan", icon: <Download className="size-4" />, show: can(role, "monitoring.read") },
    ].filter((item) => item.show);

    const persetujuanItems: NavItem[] = [
      { id: "approval", label: "Antrean Approval", path: "/approval", icon: <ShieldCheck className="size-4" />, show: can(role, "approval.read") },
      { id: "supervisor", label: "Dashboard Admin", path: "/admin-divisi", icon: <Gauge className="size-4" />, show: can(role, "approval.read") },
      { id: "tim", label: "Tim & Akses", path: "/tim", icon: <Users className="size-4" />, show: can(role, "team.read") },
    ].filter((item) => item.show);

    const platformItems: NavItem[] = [
      { id: "platform-dashboard", label: "Dashboard Platform", path: "/platform", icon: <LayoutDashboard className="size-4" />, show: isAdmin },
      { id: "pengguna", label: "Pengguna", path: "/platform/pengguna", icon: <Users className="size-4" />, show: isAdmin },
      { id: "divisi", label: "Divisi", path: "/platform/divisi", icon: <Building2 className="size-4" />, show: isAdmin },
      { id: "platform-pajak", label: "Pengaturan Pajak", path: "/platform/pajak", icon: <Percent className="size-4" />, show: isAdmin },
      { id: "platform-audit", label: "Audit & Keamanan", path: "/platform/audit", icon: <ShieldCheck className="size-4" />, show: isAdmin },
      { id: "platform-sesi", label: "Sesi Aktif", path: "/platform/sesi", icon: <MonitorSmartphone className="size-4" />, show: isAdmin },
    ].filter((item) => item.show);

    const toSidebarItems = (items: NavItem[]): SidebarItem[] =>
      items.map((item) => ({
        id: item.id,
        label: item.label,
        icon: item.icon,
        ...(item.children ? { children: item.children } : {}),
      }));

    const result: SidebarSection[] = [];

    if (klaimItems.length > 0) {
      result.push({
        title: "Klaim & Promo",
        items: toSidebarItems(klaimItems),
      });
    }

    if (persetujuanItems.length > 0) {
      result.push({
        title: "Admin & Persetujuan",
        items: toSidebarItems(persetujuanItems),
      });
    }

    if (platformItems.length > 0) {
      result.push({
        title: "Platform Superadmin",
        items: toSidebarItems(platformItems),
      });
    }

    return result;
  }, [role, isAdmin]);

  const allItems = useMemo<{ id: string; label: string; path: string; icon: React.ReactNode; show: boolean }[]>(() => [
    { id: "dashboard", label: "Dashboard", path: "/", icon: <LayoutDashboard className="size-4" />, show: true },
    { id: "entri", label: "Entri Promo", path: "/promo/entri", icon: <ClipboardList className="size-4" />, show: can(role, "entri.write") },
    { id: "realisasi", label: "Realisasi Promo", path: "/realisasi", icon: <Layers className="size-4" />, show: can(role, "monitoring.read") },
    { id: "claim", label: "Klaim Principal", path: "/claim", icon: <Receipt className="size-4" />, show: can(role, "monitoring.read") },
    { id: "pembayaran-cn", label: "Pembayaran CN", path: "/pembayaran/cn", icon: <CreditCard className="size-4" />, show: can(role, "cn.read") },
    { id: "pembayaran-tf", label: "Pembayaran TF", path: "/pembayaran/tf", icon: <CreditCard className="size-4" />, show: can(role, "cn.read") },
    { id: "cn-terpakai", label: "CN Terpakai", path: "/cn-terpakai", icon: <FileCheck2 className="size-4" />, show: can(role, "cn.read") },
    { id: "rekap-program", label: "Rekap Program", path: "/rekap/program", icon: <TrendingUp className="size-4" />, show: can(role, "monitoring.read") },
    { id: "rekap-aging", label: "Rekap Aging", path: "/rekap/aging", icon: <Clock className="size-4" />, show: can(role, "monitoring.read") },
    { id: "master", label: "Master Promo", path: "/promo/master", icon: <FileSpreadsheet className="size-4" />, show: can(role, "master.read") },
    { id: "laporan", label: "Laporan", path: "/laporan", icon: <Download className="size-4" />, show: can(role, "monitoring.read") },
    { id: "approval", label: "Antrean Approval", path: "/approval", icon: <ShieldCheck className="size-4" />, show: can(role, "approval.read") },
    { id: "supervisor", label: "Dashboard Admin", path: "/admin-divisi", icon: <Gauge className="size-4" />, show: can(role, "approval.read") },
    { id: "tim", label: "Tim & Akses", path: "/tim", icon: <Users className="size-4" />, show: can(role, "team.read") },
    { id: "platform-dashboard", label: "Dashboard Platform", path: "/platform", icon: <LayoutDashboard className="size-4" />, show: isAdmin },
    { id: "pengguna", label: "Pengguna", path: "/platform/pengguna", icon: <Users className="size-4" />, show: isAdmin },
    { id: "divisi", label: "Divisi", path: "/platform/divisi", icon: <Building2 className="size-4" />, show: isAdmin },
    { id: "platform-pajak", label: "Pengaturan Pajak", path: "/platform/pajak", icon: <Percent className="size-4" />, show: isAdmin },
    { id: "platform-audit", label: "Audit & Keamanan", path: "/platform/audit", icon: <ShieldCheck className="size-4" />, show: isAdmin },
    { id: "platform-sesi", label: "Sesi Aktif", path: "/platform/sesi", icon: <MonitorSmartphone className="size-4" />, show: isAdmin },
    { id: "profil", label: "Profil", path: "/profil", icon: <User className="size-4" />, show: true },
  ], [role, isAdmin]);

  const activeId = (() => {
    if (location.pathname.startsWith("/pembayaran/tf")) return "pembayaran-tf";
    if (location.pathname.startsWith("/pembayaran/cn")) return "pembayaran-cn";
    if (location.pathname === "/cn" || location.pathname.startsWith("/cn/")) {
      return location.search.includes("jenis=TF") ? "pembayaran-tf" : "pembayaran-cn";
    }
    return (
      allItems
        .filter((item) => item.path !== "/" && location.pathname.startsWith(item.path))
        .sort((a, b) => b.path.length - a.path.length)[0]?.id ?? "dashboard"
    );
  })();

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const userDisplayName = user?.full_name || user?.username || "Pengguna";
  const userInitials = userDisplayName
    .split(" ")
    .map((n) => n[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

  return (
    <div className="fixed inset-0 flex h-full w-full overflow-hidden bg-ground text-ink-12 overscroll-none">
      {/* Sidebar with independent scroll */}
      <Sidebar
        sections={sections}
        activeId={activeId}
        onActiveChange={(id) => {
          const target = allItems.find((item) => item.id === id);
          if (target) navigate(target.path);
        }}
        header={<span className="block truncate text-sm font-semibold text-ink-12">PT Pintu Tiga Raharja</span>}
      />

      {/* Main content column with independent scroll */}
      <div className="flex min-w-0 flex-1 flex-col h-full overflow-hidden">
        <header className="shrink-0 z-30 flex h-[52px] items-center justify-between gap-3 border-b border-line bg-panel px-4 sm:px-6">
          <div className="min-w-0">
            <p className="truncate text-sm text-ink-12">
              {activeDivision?.label ?? "Belum ada divisi"}
              <span className="ml-2 text-xs text-ink-10">({ROLE_LABEL[role] ?? role})</span>
            </p>
          </div>

          <div className="flex items-center gap-3">
            <CommandPaletteTrigger />

            {/* Profile Avatar Dropdown Menu */}
            <div className="relative" ref={profileMenuRef}>
              <button
                type="button"
                onClick={() => setProfileOpen((prev) => !prev)}
                className="flex items-center gap-2 rounded-full p-0.5 outline-none hover:ring-2 hover:ring-ink-4 focus-ring"
                aria-expanded={profileOpen}
                aria-haspopup="true"
                title="Menu Pengguna"
              >
                <div className="size-8 rounded-full bg-ink-12 text-ink-1 flex items-center justify-center text-xs font-semibold">
                  {userInitials || <User className="size-4" />}
                </div>
                <ChevronDown className="size-3.5 text-ink-10 mr-1 hidden sm:block" />
              </button>

              {profileOpen && (
                <div className="absolute right-0 top-full mt-2 w-60 rounded-xl border border-line bg-panel p-1.5 z-50">
                  {/* User profile header summary */}
                  <div className="px-3 py-2 border-b border-line">
                    <p className="text-xs font-semibold text-ink-12 truncate">{userDisplayName}</p>
                    <p className="text-[11px] text-ink-10 font-mono truncate">{user?.username}</p>
                    <div className="mt-1.5 flex items-center gap-1.5">
                      <span className="inline-flex rounded bg-ink-3 px-1.5 py-0.5 text-[10px] text-ink-11 font-medium">
                        {ROLE_LABEL[role] ?? role}
                      </span>
                      {activeDivision && (
                        <span className="inline-flex rounded bg-ink-3 px-1.5 py-0.5 text-[10px] text-ink-11 font-mono">
                          {activeDivision.code}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Menu Options */}
                  <div className="py-1">
                    <button
                      type="button"
                      onClick={() => {
                        setProfileOpen(false);
                        navigate("/profil");
                      }}
                      className="flex w-full items-center gap-2.5 rounded-lg px-3 py-1.5 text-xs text-ink-12 hover:bg-ink-3 transition-colors text-left"
                    >
                      <User className="size-3.5 text-ink-10" />
                      Profil & Kata Sandi
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setProfileOpen(false);
                        openDivisionModal();
                      }}
                      className="flex w-full items-center gap-2.5 rounded-lg px-3 py-1.5 text-xs text-ink-12 hover:bg-ink-3 transition-colors text-left"
                    >
                      <ArrowLeftRight className="size-3.5 text-ink-10" />
                      Ganti Divisi
                    </button>
                  </div>

                  <div className="border-t border-line my-1" />

                  <div>
                    <button
                      type="button"
                      onClick={() => {
                        setProfileOpen(false);
                        void handleLogout();
                      }}
                      className="flex w-full items-center gap-2.5 rounded-lg px-3 py-1.5 text-xs text-[var(--status-rejected-text)] hover:bg-[var(--status-rejected-tint)] transition-colors text-left"
                    >
                      <LogOut className="size-3.5" />
                      Keluar (Sign Out)
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        {mustChangePassword && (
          <div className="shrink-0 border-b border-line bg-[var(--status-review-tint)] px-4 py-2 text-xs text-[var(--status-review-text)] sm:px-6">
            Password Anda perlu diganti. Buka menu Profil di pojok kanan atas untuk memperbarui password Anda.
          </div>
        )}

        {/* Scrollable content container */}
        <main className="flex-1 overflow-y-auto overscroll-contain px-4 py-6 sm:px-6">
          <div className="mx-auto w-full max-w-[1200px]">
            <Outlet />
          </div>
        </main>
      </div>

      <CommandPalette />
      <DivisionModal />
      <EntriPromoModal />
    </div>
  );
}
