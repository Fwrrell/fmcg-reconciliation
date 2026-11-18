import { Badge, type BadgeTone } from "@/components/easyui/badge";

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

const TONES: Record<string, BadgeTone> = {
  DRAFT: "neutral",
  SUBMITTED: "warning",
  APPROVED: "success",
  REJECTED: "danger",
  NEED_REVIEW: "warning",
  QUEUED: "neutral",
  PROCESSING: "neutral",
  EXTRACTED: "neutral",
  FAILED: "danger",
  CANCELLED: "neutral",
  COMPLETED: "success",
};

export function StatusBadge({ status, className }: { status: string; className?: string }) {
  const tone = TONES[status] ?? "neutral";
  const isPulse = status === "PROCESSING" || status === "QUEUED";

  return (
    <Badge variant="soft" tone={tone} dot pulse={isPulse} className={className}>
      {LABELS[status] ?? status}
    </Badge>
  );
}

export function statusLabel(status: string): string {
  return LABELS[status] ?? status;
}
