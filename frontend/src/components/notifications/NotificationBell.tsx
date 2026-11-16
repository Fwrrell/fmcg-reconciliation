import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Bell, ChevronRight } from "lucide-react";

/**
 * UI-only until `/notifications` exists: the bell shows an honest empty panel,
 * never a fabricated unread count.
 */
export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: MouseEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label="Notifikasi"
        aria-expanded={open}
        aria-haspopup="dialog"
        className="grid size-8 place-items-center rounded-lg text-ink-11 transition-colors hover:bg-ink-3 hover:text-ink-12 focus-ring"
      >
        <Bell className="size-4" aria-hidden="true" />
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Notifikasi"
          className="absolute right-0 top-10 z-[110] w-[320px] rounded-xl bg-overlay p-1.5 shadow-[var(--shadow-menu)]"
        >
          <div className="flex items-center justify-between px-2.5 pb-1.5 pt-1.5">
            <span className="text-sm text-ink-12">Notifikasi</span>
            <span className="inline-flex h-5 items-center rounded-full bg-ink-3 px-2 text-[11px] text-ink-10">0 baru</span>
          </div>

          <div className="rounded-lg bg-ink-2 px-3 py-6 text-center">
            <p className="text-sm text-ink-12">Belum ada notifikasi</p>
            <p className="mt-1 text-xs text-ink-11">Notifikasi persetujuan dan job akan muncul di sini.</p>
          </div>

          <Link
            to="/notifikasi"
            onClick={() => setOpen(false)}
            className="mt-1 flex h-9 items-center justify-between rounded-lg px-2.5 text-sm text-ink-11 transition-colors hover:bg-ink-3 hover:text-ink-12 focus-ring"
          >
            Lihat semua notifikasi
            <ChevronRight className="size-4 text-ink-10" aria-hidden="true" />
          </Link>
        </div>
      )}
    </div>
  );
}
