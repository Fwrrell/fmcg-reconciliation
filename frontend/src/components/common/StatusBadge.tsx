const LABELS: Record<string, string> = {
  DRAFT: "Draf",
  SUBMITTED: "Menunggu",
  APPROVED: "Disetujui",
  REJECTED: "Ditolak",
  NEED_REVIEW: "Perlu dicek",
  QUEUED: "Antrian",
  PROCESSING: "Diproses",
  EXTRACTED: "Terekstrak",
  FAILED: "Gagal",
  CANCELLED: "Dibatalkan",
  COMPLETED: "Selesai",
};

const TONES: Record<string, { tint: string; text: string; dot: string }> = {
  DRAFT: { tint: "bg-[var(--status-draft-tint)]", text: "text-[var(--status-draft-text)]", dot: "bg-[var(--status-draft-solid)]" },
  SUBMITTED: { tint: "bg-[var(--status-submitted-tint)]", text: "text-[var(--status-submitted-text)]", dot: "bg-[var(--status-submitted-solid)]" },
  APPROVED: { tint: "bg-[var(--status-approved-tint)]", text: "text-[var(--status-approved-text)]", dot: "bg-[var(--status-approved-solid)]" },
  REJECTED: { tint: "bg-[var(--status-rejected-tint)]", text: "text-[var(--status-rejected-text)]", dot: "bg-[var(--status-rejected-solid)]" },
  NEED_REVIEW: { tint: "bg-[var(--status-review-tint)]", text: "text-[var(--status-review-text)]", dot: "bg-[var(--status-review-solid)]" },
};

const NEUTRAL = { tint: "bg-ink-3", text: "text-ink-11", dot: "bg-ink-9" };

export function StatusBadge({ status }: { status: string }) {
  const tone = TONES[status] ?? NEUTRAL;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs ${tone.tint} ${tone.text}`}>
      <span className={`size-1.5 rounded-full ${tone.dot}`} aria-hidden="true" />
      {LABELS[status] ?? status}
    </span>
  );
}

export function statusLabel(status: string): string {
  return LABELS[status] ?? status;
}
