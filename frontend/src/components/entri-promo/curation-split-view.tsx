import { AlertTriangle, CheckCircle2, FileText, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  LOW_CONFIDENCE_THRESHOLD,
  formatConfidence,
  formatFileSize,
  formatRupiah,
  getDraftConfidence,
  getDraftStatus,
  getMimeLabel,
  getMissingFields,
  parseNumericInput,
  parseTaxRate,
} from "@/lib/promo";
import { DraftStatusBadge } from "./draft-badges";
import { PromoFields } from "./promo-fields";
import type {
  PromoDraft,
  PromoFieldErrors,
  PromoFormValues,
  PromoSource,
} from "@/types/promo";

interface CurationSplitViewProps {
  draft: PromoDraft;
  divisionId: string;
  isPreviewLoading: boolean;
  onChange: (patch: Partial<PromoFormValues>, source?: PromoSource) => void;
  /** Field errors stay quiet until the user has edited or tried to save. */
  showErrors?: boolean;
}

/** Size and type are optional: a deep-linked kurasi page has no local File. */
function describeFile(draft: PromoDraft) {
  const parts = [
    draft.fileSize === null ? null : formatFileSize(draft.fileSize),
    draft.mimeType === null ? null : getMimeLabel(draft.mimeType),
  ].filter((part): part is string => Boolean(part));

  return parts.length > 0 ? parts.join(" · ") : "–";
}

export function CurationSplitView({
  draft,
  divisionId,
  isPreviewLoading,
  onChange,
  showErrors = false,
}: CurationSplitViewProps) {
  const confidence = getDraftConfidence(draft);
  const missingFields = getMissingFields(draft);
  const isLowConfidence = confidence < LOW_CONFIDENCE_THRESHOLD;
  const fieldErrors: PromoFieldErrors = {};

  // Validate on blur and submit, not on first paint: an untouched empty field is
  // not an error yet, it is just empty.
  if (showErrors) {
    if (!draft.promoCode.trim()) {
      fieldErrors.promoCode = "Kode promo wajib diisi.";
    }
    if (!draft.namaPromo.trim()) {
      fieldErrors.namaPromo = "Nama promo wajib diisi.";
    }
    if (!draft.promoType) {
      fieldErrors.promoType = "Pilih jenis promo.";
    }
    if (parseNumericInput(draft.grossAmount) <= 0) {
      fieldErrors.grossAmount = "Nominal harus lebih dari 0.";
    }
    if (draft.useTax) {
      const rate = parseTaxRate(draft.taxRate);
      if (rate <= 0 || rate > 100) {
        fieldErrors.taxRate = "Tarif PPN harus antara 1 dan 100.";
      }
    }
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,0.92fr)_minmax(0,1.08fr)]">
      <div className="lg:sticky lg:top-0 lg:self-start">
        <div className="rounded-2xl border border-slate-200 bg-slate-50 p-3">
          <div className="flex items-start justify-between gap-2">
            <div className="flex min-w-0 items-start gap-2">
              <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-500">
                <FileText className="h-4 w-4" />
              </div>
              <div className="min-w-0">
                <p className="truncate text-xs font-medium text-slate-800">
                  {draft.fileName}
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  {describeFile(draft)}
                </p>
              </div>
            </div>
            <DraftStatusBadge status={getDraftStatus(draft)} />
          </div>

          <div className="relative mt-3 overflow-hidden rounded-xl border border-slate-200 bg-white">
            {isPreviewLoading ? (
              <div className="flex h-90 items-center justify-center gap-2 text-xs text-slate-400">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Memuat pratinjau...
              </div>
            ) : draft.previewUrl ? (
              <img
                src={draft.previewUrl}
                alt={`Pratinjau ${draft.fileName}`}
                className="max-h-90 w-full object-contain"
              />
            ) : (
              <div className="flex h-60 items-center justify-center text-xs text-slate-400">
                Pratinjau dokumen tidak tersedia.
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-4">
        {draft.submitted && (
          <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-emerald-800">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Entri berhasil disimpan
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-emerald-700">
              {draft.promoCode || "-"} ·{" "}
              {formatRupiah(parseNumericInput(draft.grossAmount))} · status
              SUBMITTED. Data sudah masuk ke halaman Monitoring.
            </p>
          </div>
        )}

        {!draft.submitted && isLowConfidence && (
          <div className="mb-4 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>
              {missingFields.length > 0
                ? `Lengkapi field berikut sebelum submit: ${missingFields.join(", ")}.`
                : `Keyakinan draf ${formatConfidence(confidence)} masih di bawah ambang 75%. Periksa kembali nilai yang bertanda.`}
            </span>
          </div>
        )}

        {draft.error && (
          <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
            {draft.error}
          </div>
        )}

        <div className="mb-4 flex items-center justify-between gap-2">
          <div>
            <p className="text-xs font-semibold text-slate-900">
              Form hasil scan
            </p>
            <p className="mt-0.5 text-[11px] text-slate-500">
              Disimpan sebagai draf · tidak langsung masuk tabel utama
            </p>
          </div>
          <div className="text-right">
            <p className="text-[10px] uppercase tracking-wider text-slate-400">
              AI CONFIDENCE
            </p>
            <p
              className={cn(
                "text-sm font-semibold",
                isLowConfidence ? "text-amber-600" : "text-emerald-600",
              )}
            >
              {missingFields.length > 0 ? "0%" : formatConfidence(confidence)}
            </p>
          </div>
        </div>

        <PromoFields
          values={draft}
          meta={draft.meta}
          errors={fieldErrors}
          divisionId={divisionId}
          onChange={onChange}
          disabled={draft.submitted}
          handwrittenCode={draft.handwrittenCode}
        />
      </div>
    </div>
  );
}
