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

const sourceConfig: Record<
  PromoSource,
  { label: string; className: string; Icon: typeof FileText }
> = {
  file_name: {
    label: "Nama file",
    className: "border-slate-200 bg-slate-50 text-slate-600",
    Icon: FileText,
  },
  ai: {
    label: "AI",
    className: "border-sky-200 bg-sky-50 text-sky-700",
    Icon: Sparkles,
  },
  master: {
    label: "Master",
    className: "border-violet-200 bg-violet-50 text-violet-700",
    Icon: FileBadge,
  },
  manual: {
    label: "Manual",
    className: "border-emerald-200 bg-emerald-50 text-emerald-700",
    Icon: PencilLine,
  },
};

export function SourceChip({
  meta,
  empty = false,
}: {
  meta?: FieldMeta;
  empty?: boolean;
}) {
  if (!meta) return null;

  if (empty) {
    return (
      <span className="inline-flex items-center rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-medium text-slate-400">
        Belum diisi
      </span>
    );
  }

  const config = sourceConfig[meta.source];
  const confidence = formatConfidence(meta.confidence);
  const isLow =
    meta.confidence !== null && meta.confidence < LOW_CONFIDENCE_THRESHOLD;

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium",
        isLow
          ? "border-amber-200 bg-amber-50 text-amber-700"
          : config.className,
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

const statusConfig: Record<DraftStatus, { label: string; className: string }> =
  {
    ready: {
      label: "Siap",
      className: "border-emerald-200 bg-emerald-50 text-emerald-700",
    },
    needs_review: {
      label: "Perlu dicek",
      className: "border-amber-200 bg-amber-50 text-amber-700",
    },
    submitted: {
      label: "Tersimpan",
      className: "border-slate-200 bg-slate-100 text-slate-600",
    },
  };

export function DraftStatusBadge({ status }: { status: DraftStatus }) {
  const config = statusConfig[status];

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-medium",
        config.className,
      )}
    >
      {config.label}
    </span>
  );
}

const noticeConfig = {
  success: {
    className: "border-emerald-200 bg-emerald-50 text-emerald-700",
    Icon: CheckCircle2,
  },
  warning: {
    className: "border-amber-200 bg-amber-50 text-amber-800",
    Icon: AlertTriangle,
  },
  info: {
    className: "border-sky-200 bg-sky-50 text-sky-700",
    Icon: Info,
  },
};

export function NoticeBanner({ notice }: { notice: Notice | null }) {
  if (!notice) return null;

  const config = noticeConfig[notice.tone];

  return (
    <div
      className={cn(
        "mb-4 flex items-start gap-2 rounded-xl border p-3 text-xs",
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
    <div className="flex items-center gap-2.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-[11px] leading-relaxed text-slate-500 h-full">
      <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-slate-400" />
      <span className="text-[12px]">Entri promo yang Anda buat tidak dapat Anda setujui sendiri.</span>
    </div>
  );
}
