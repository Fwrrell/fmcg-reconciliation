const LABELS: Record<string, string> = {
  INVITED: "Diundang",
  ACTIVE: "Aktif",
  SUSPENDED: "Ditangguhkan",
  LOCKED: "Terkunci",
};

const CLASSES: Record<string, string> = {
  ACTIVE: "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]",
  INVITED: "bg-[var(--status-submitted-tint)] text-[var(--status-submitted-text)]",
  SUSPENDED: "bg-[var(--status-review-tint)] text-[var(--status-review-text)]",
  LOCKED: "bg-ink-3 text-ink-11",
};

export function MemberStatusPill({ status }: { status: string }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs ${CLASSES[status] ?? "bg-ink-3 text-ink-11"}`}>
      {LABELS[status] ?? status}
    </span>
  );
}
