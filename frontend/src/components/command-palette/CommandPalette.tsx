import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import type { LucideIcon } from "lucide-react";
import {
  ArrowLeftRight,
  BarChart3,
  Bell,
  Building2,
  ClipboardList,
  CreditCard,
  Download,
  FileSpreadsheet,
  Gauge,
  LayoutDashboard,
  Search,
  Server,
  ShieldCheck,
  UploadCloud,
  User,
  Users,
} from "lucide-react";
import { can, roleFor } from "@/lib/permissions";
import { useAuthStore } from "@/store/useAuthStore";

/** The topbar trigger and the palette live in different trees; an event keeps them decoupled. */
export const OPEN_COMMAND_PALETTE_EVENT = "siak:open-command-palette";

export function CommandPaletteTrigger({ className = "" }: { className?: string }) {
  return (
    <button
      type="button"
      onClick={() => window.dispatchEvent(new Event(OPEN_COMMAND_PALETTE_EVENT))}
      aria-label="Buka perintah cepat"
      className={`inline-flex h-8 items-center gap-2 rounded-lg bg-panel border border-line px-3 text-xs text-ink-11 transition-colors hover:text-ink-12 focus-ring ${className}`}
    >
      <Search className="size-3.5" aria-hidden="true" />
      Cari
      <kbd className="inline-flex h-[18px] items-center rounded-[3px] bg-ink-3 px-1 font-sans text-[11px] text-ink-10">
        ⌘K
      </kbd>
    </button>
  );
}

type CommandGroup = "Navigasi" | "Platform" | "Aksi";

type Command = {
  id: string;
  label: string;
  hint: string;
  group: CommandGroup;
  icon: LucideIcon;
  run: () => void;
};

export default function CommandPalette() {
  const navigate = useNavigate();
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const isAdmin = useAuthStore((state) => state.isAdmin);
  const openDivisionModal = useAuthStore((state) => state.openDivisionModal);

  const role = roleFor(divisions, activeDivisionId);

  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const restoreFocusRef = useRef<HTMLElement | null>(null);

  // Every entry is gated by the same permission the router uses, so the palette
  // never offers a destination the account cannot open.
  const commands = useMemo<Command[]>(() => {
    const nav: { id: string; label: string; path: string; icon: LucideIcon; show: boolean }[] = [
      { id: "dashboard", label: "Dasbor", path: "/", icon: LayoutDashboard, show: true },
      { id: "entri", label: "Entri Promo", path: "/promo/entri", icon: ClipboardList, show: can(role, "entri.write") },
      { id: "pembayaran-cn", label: "Pembayaran CN", path: "/pembayaran/cn", icon: CreditCard, show: can(role, "cn.read") },
      { id: "pembayaran-tf", label: "Pembayaran TF", path: "/pembayaran/tf", icon: CreditCard, show: can(role, "cn.read") },
      { id: "import", label: "Impor Dokumen (Vermis / FCID / Retur)", path: "/import", icon: UploadCloud, show: can(role, "entri.write") },
      { id: "monitoring", label: "Monitoring", path: "/promo/monitoring", icon: BarChart3, show: can(role, "monitoring.read") },
      { id: "master", label: "Master Promo", path: "/promo/master", icon: FileSpreadsheet, show: can(role, "master.read") },
      { id: "laporan", label: "Laporan & Ekspor", path: "/laporan", icon: Download, show: can(role, "monitoring.read") },
      { id: "approval", label: "Antrian approval", path: "/approval", icon: ShieldCheck, show: can(role, "approval.read") },
      { id: "admin-divisi", label: "Dasbor Admin Divisi", path: "/admin-divisi", icon: Gauge, show: can(role, "approval.read") },
      { id: "tim", label: "Tim & akses", path: "/tim", icon: Users, show: can(role, "team.read") },
      { id: "notifikasi", label: "Notifikasi", path: "/notifikasi", icon: Bell, show: true },
      { id: "profil", label: "Profil & Keamanan", path: "/profil", icon: User, show: true },
    ];

    const platform: { id: string; label: string; path: string; icon: LucideIcon }[] = [
      { id: "platform", label: "Dasbor platform", path: "/platform", icon: LayoutDashboard },
      { id: "pengguna", label: "Pengguna platform", path: "/platform/pengguna", icon: Users },
      { id: "divisi", label: "Divisi platform", path: "/platform/divisi", icon: Building2 },
      { id: "audit", label: "Audit & keamanan", path: "/platform/audit", icon: ShieldCheck },
      { id: "sesi", label: "Sesi aktif", path: "/platform/sesi", icon: Server },
    ];

    return [
      ...nav
        .filter((item) => item.show)
        .map((item) => ({
          id: item.id,
          label: item.label,
          hint: "Buka halaman",
          group: "Navigasi" as const,
          icon: item.icon,
          run: () => navigate(item.path),
        })),
      ...(isAdmin
        ? platform.map((item) => ({
            id: item.id,
            label: item.label,
            hint: "Konsol platform",
            group: "Platform" as const,
            icon: item.icon,
            run: () => navigate(item.path),
          }))
        : []),
      ...(divisions.length > 1
        ? [
            {
              id: "switch-division",
              label: "Ganti divisi aktif",
              hint: "Pilih divisi lain",
              group: "Aksi" as const,
              icon: ArrowLeftRight,
              run: openDivisionModal,
            },
          ]
        : []),
    ];
  }, [navigate, openDivisionModal, role, isAdmin, divisions.length]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter((command) => `${command.label} ${command.hint}`.toLowerCase().includes(q));
  }, [commands, query]);

  const close = () => {
    setOpen(false);
    setQuery("");
    setActive(0);
    restoreFocusRef.current?.focus();
    restoreFocusRef.current = null;
  };

  useEffect(() => {
    const openFromTrigger = () => {
      restoreFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      setQuery("");
      setActive(0);
      setOpen(true);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (open) {
          setOpen(false);
          setQuery("");
          setActive(0);
        } else {
          restoreFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
          setQuery("");
          setActive(0);
          setOpen(true);
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener(OPEN_COMMAND_PALETTE_EVENT, openFromTrigger);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener(OPEN_COMMAND_PALETTE_EVENT, openFromTrigger);
    };
  }, [open]);

  // Autofocus the field and lock the page behind the dialog.
  useEffect(() => {
    if (!open) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const frame = window.requestAnimationFrame(() => inputRef.current?.focus());
    return () => {
      document.body.style.overflow = previousOverflow;
      window.cancelAnimationFrame(frame);
    };
  }, [open]);

  if (!open) return null;

  const runAt = (index: number) => {
    const command = filtered[index];
    if (!command) return;
    close();
    command.run();
  };

  const onInputKeyDown = (event: ReactKeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((index) => (filtered.length ? (index + 1) % filtered.length : 0));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((index) => (filtered.length ? (index - 1 + filtered.length) % filtered.length : 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      runAt(active);
    }
  };

  let lastGroup: CommandGroup | null = null;

  // The palette is a modal surface: Esc closes from anywhere, Tab stays inside.
  const onPanelKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      close();
      return;
    }
    if (event.key !== "Tab" || !panelRef.current) return;
    const focusable = panelRef.current.querySelectorAll<HTMLElement>('input, button:not([disabled])');
    if (focusable.length === 0) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };

  return (
    <div className="fixed inset-0 z-[var(--z-modal)] flex items-start justify-center px-4 pt-[16vh]">
      <div className="absolute inset-0 bg-[var(--backdrop)]" onClick={close} aria-hidden="true" />
      <div
        ref={panelRef}
        onKeyDown={onPanelKeyDown}
        role="dialog"
        aria-modal="true"
        aria-label="Perintah cepat"
        className="relative w-full max-w-[560px] overflow-hidden rounded-xl border border-line bg-overlay"
      >
        <div className="flex items-center gap-2 border-b-[0.5px] border-line px-3">
          <Search className="size-4 shrink-0 text-ink-10" aria-hidden="true" />
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setActive(0);
            }}
            onKeyDown={onInputKeyDown}
            placeholder="Cari halaman atau perintah"
            aria-label="Cari halaman atau perintah"
            aria-controls="command-listbox"
            aria-activedescendant={filtered[active] ? `command-${filtered[active].id}` : undefined}
            className="h-12 min-w-0 flex-1 bg-transparent text-sm text-ink-12 outline-none placeholder:text-ink-10"
          />
          <kbd className="inline-flex h-[18px] shrink-0 items-center rounded-[3px] bg-ink-3 px-1 font-sans text-[11px] text-ink-10">
            Esc
          </kbd>
        </div>

        {filtered.length === 0 ? (
          <div className="px-4 py-8 text-center">
            <p className="text-sm text-ink-12">Tidak ada perintah yang cocok</p>
            <p className="mt-1 text-xs text-ink-11">Coba kata lain seperti “pengguna”, “audit”, atau “divisi”.</p>
          </div>
        ) : (
          <ul id="command-listbox" role="listbox" aria-label="Daftar perintah" className="max-h-[320px] overflow-y-auto p-1.5">
            {filtered.map((command, index) => {
              const showGroup = command.group !== lastGroup;
              lastGroup = command.group;
              const Icon = command.icon;
              return (
                <li key={command.id} role="presentation">
                  {showGroup && <p className="px-2.5 pb-1 pt-2 text-xs text-ink-10">{command.group}</p>}
                  <button
                    type="button"
                    id={`command-${command.id}`}
                    role="option"
                    aria-selected={index === active}
                    onMouseEnter={() => setActive(index)}
                    onClick={() => runAt(index)}
                    className={`flex h-10 w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-sm transition-colors focus-ring ${
                      index === active ? "bg-ink-3 text-ink-12" : "text-ink-11"
                    }`}
                  >
                    <Icon className="size-4 shrink-0 text-ink-10" aria-hidden="true" />
                    <span className="min-w-0 flex-1 truncate">{command.label}</span>
                    <span className="shrink-0 text-xs text-ink-10">{command.hint}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}

        <p className="border-t-[0.5px] border-line px-3 py-2 text-xs text-ink-10">
          Pencarian data entri, promo, dan pengguna menunggu API backend. Perintah di sini hanya navigasi.
        </p>
      </div>
    </div>
  );
}
