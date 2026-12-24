import { Badge, type BadgeTone } from "@/components/easyui/badge";

const LABELS: Record<string, string> = {
  DRAFT: "Draf",
  SUBMITTED: "Menunggu",
  APPROVED: "Disetujui",
  REJECTED: "Ditolak",
  NEED_REVIEW: "Perlu Review",
  QUEUED: "Antrean",
  PROCESSING: "Diproses",
  EXTRACTED: "Terekstrak",
  FAILED: "Gagal",
  CANCELLED: "Dibatalkan",
  HIDDEN: "Hidden (Habis)",
  COMPLETED: "Selesai",
  STAGED: "Menunggu Review",
  PENDING_APPROVAL: "Menunggu Persetujuan",
  POSTED: "Posted",
  BELUM_DIAJUKAN: "Belum Diajukan",
  DIAJUKAN: "Diajukan",
  DIVERIFIKASI: "Diverifikasi",
  DISETUJUI: "Disetujui",
  DITOLAK: "Ditolak",
  BELUM_DIPAKAI: "Belum Dipakai",
  SEBAGIAN: "Sebagian",
  TERPAKAI_PENUH: "Terpakai Penuh",
  LEBIH_PAKAI: "Lebih Pakai",
  SELESAI: "Selesai",
  SUDAH_CN_BELUM_DIPAKAI: "Sudah CN, Belum Dipakai",
  SUDAH_CLAIM_BELUM_CN: "Sudah Claim, Belum CN",
  BELUM_CLAIM: "Belum Claim",
  ANOMALI: "Anomali",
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
  HIDDEN: "neutral",
  COMPLETED: "success",
  STAGED: "warning",
  PENDING_APPROVAL: "warning",
  POSTED: "success",
  BELUM_DIAJUKAN: "neutral",
  DIAJUKAN: "warning",
  DIVERIFIKASI: "warning",
  DISETUJUI: "success",
  DITOLAK: "danger",
  BELUM_DIPAKAI: "neutral",
  SEBAGIAN: "warning",
  TERPAKAI_PENUH: "success",
  LEBIH_PAKAI: "danger",
  SELESAI: "success",
  SUDAH_CN_BELUM_DIPAKAI: "neutral",
  SUDAH_CLAIM_BELUM_CN: "warning",
  BELUM_CLAIM: "danger",
  ANOMALI: "warning",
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
