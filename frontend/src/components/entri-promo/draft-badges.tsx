import {
  AlertTriangle,
  CheckCircle2,
  FileBadge,
  FileText,
  Info,
  PencilLine,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { LOW_CONFIDENCE_THRESHOLD, formatConfidence } from "@/lib/promo";
import type {
  DraftStatus,
  FieldMeta,
  Notice,
  PromoSource,
} from "@/types/promo";

// Provenance is identity, not status: the icon and label carry it, so the chip
// stays neutral and hue is spent only on a real low-confidence warning.
const sourceConfig: Record<
  PromoSource,
  { label: string; Icon: typeof FileText }
> = {
  file_name: { label: "Nama file", Icon: FileText },
  ai: { label: "AI", Icon: Sparkles },
  master: { label: "Master", Icon: FileBadge },
  manual: { label: "Manual", Icon: PencilLine },
};

const chipBase =
  "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] leading-4";

export function SourceChip({
  meta,
  empty = false,
}: {
  meta?: FieldMeta;
  empty?: boolean;
}) {
  if (!meta) return null;

  if (empty) {
    return <span className={cn(chipBase, "bg-ink-2 text-ink-10")}>Belum diisi</span>;
  }

  const config = sourceConfig[meta.source];
  const confidence = formatConfidence(meta.confidence);
  const isLow =
    meta.confidence !== null && meta.confidence < LOW_CONFIDENCE_THRESHOLD;

  return (
    <span
      className={cn(
        chipBase,
        isLow
          ? "bg-[var(--status-review-tint)] text-[var(--status-review-text)]"
          : "border border-line bg-panel text-ink-11",
      )}
    >
      {isLow ? (
        <AlertTriangle className="h-2.5 w-2.5" />
      ) : (
        <config.Icon className="h-2.5 w-2.5" />
      )}
      {config.label}
      {confidence && <span className="opacity-70">· {confidence}</span>}
    </span>
  );
}

const statusConfig: Record<DraftStatus, { label: string; className: string }> = {
  ready: {
    label: "Siap",
    className:
      "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]",
  },
  needs_review: {
    label: "Perlu dicek",
    className:
      "bg-[var(--status-review-tint)] text-[var(--status-review-text)]",
  },
  submitted: {
    label: "Tersimpan",
    className: "border border-line bg-panel text-ink-11",
  },
};

export function DraftStatusBadge({ status }: { status: DraftStatus }) {
  const config = statusConfig[status];

  return (
    <span className={cn(chipBase, config.className)}>{config.label}</span>
  );
}

const noticeConfig = {
  success: {
    className: "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]",
    Icon: CheckCircle2,
  },
  warning: {
    className: "bg-[var(--status-review-tint)] text-[var(--status-review-text)]",
    Icon: AlertTriangle,
  },
  info: {
    className: "bg-[var(--status-submitted-tint)] text-[var(--status-submitted-text)]",
    Icon: Info,
  },
};

export function NoticeBanner({ notice }: { notice: Notice | null }) {
  if (!notice) return null;

  const config = noticeConfig[notice.tone];

  return (
    <div
      role={notice.tone === "warning" ? "alert" : "status"}
      className={cn(
        "mb-4 flex items-start gap-2 rounded-lg p-3 text-xs",
        config.className,
      )}
    >
      <config.Icon className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      <span>{notice.message}</span>
    </div>
  );
}

export function MakerCheckerNote() {
  return (
    <div className="flex h-full items-center gap-2.5 rounded-lg bg-ink-2 px-3 py-2.5 text-xs leading-relaxed text-ink-11">
      <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-ink-10" />
      <span>Entri promo yang Anda buat tidak dapat Anda setujui sendiri.</span>
    </div>
  );
}
