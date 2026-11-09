import { AlertTriangle,  FileText, Image as ImageIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  LOW_CONFIDENCE_THRESHOLD,
  formatConfidence,
  formatFileSize,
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
  PromoFormField,
  PromoFormValues,
} from "@/types/promo";

interface CurationSplitViewProps {
  draft: PromoDraft;
  onChange: (
    patch: Partial<PromoFormValues>,
    manualFields?: PromoFormField[],
  ) => void;
}

export function CurationSplitView({ draft, onChange }: CurationSplitViewProps) {
  const confidence = getDraftConfidence(draft);
  const missingFields = getMissingFields(draft);
  const isLowConfidence = confidence < LOW_CONFIDENCE_THRESHOLD;
  const isPdf = draft.mimeType === "application/pdf";
  const fieldErrors: PromoFieldErrors = {};

  if (!draft.promoCode.trim()) {
    fieldErrors.promoCode = "Kode promo wajib diisi.";
  }
  if (!draft.criteria.trim()) {
      fieldErrors.criteria = "Kriteria wajib diisi.";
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

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,0.92fr)_minmax(0,1.08fr)]">
      <div className="lg:sticky lg:top-0 lg:self-start">
        <div className="rounded-2xl border border-slate-200 bg-slate-50 p-3">
          <div className="flex items-start justify-between gap-2">
            <div className="flex min-w-0 items-start gap-2">
              <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-500">
                {isPdf ? (
                  <FileText className="h-4 w-4" />
                ) : (
                  <ImageIcon className="h-4 w-4" />
                )}
              </div>
              <div className="min-w-0">
                <p className="truncate text-xs font-medium text-slate-800">
                  {draft.fileName}
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  {formatFileSize(draft.fileSize)} · {getMimeLabel(draft.mimeType)}
                </p>
              </div>
            </div>
            <DraftStatusBadge status={getDraftStatus(draft)} />
          </div>

          <div className="mt-3 overflow-hidden rounded-xl border border-slate-200 bg-white">
            {draft.previewUrl ? (
              isPdf ? (
                <iframe
                  src={draft.previewUrl}
                  title={`Pratinjau ${draft.fileName}`}
                  className="h-90 w-full"
                />
              ) : (
                <img
                  src={draft.previewUrl}
                  alt={`Pratinjau ${draft.fileName}`}
                  className="max-h-90 w-full object-contain"
                />
              )
            ) : (
              <div className="flex h-60 items-center justify-center text-xs text-slate-400">
                Pratinjau dokumen tidak tersedia.
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-4">
        {draft.submitted ? (
          null
        ) : isLowConfidence ? (
          <div className="mb-4 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>
              {missingFields.length > 0
                ? `Lengkapi field berikut sebelum submit: ${missingFields.join(", ")}.`
                : `Keyakinan draf ${formatConfidence(confidence)} masih di bawah ambang 75%. Periksa kembali nilai yang bertanda.`}
            </span>
          </div>
          ) : null}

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
              {missingFields.length > 0
                ? "0%"
                : formatConfidence(confidence)}
            </p>
          </div>
        </div>

        <PromoFields
          values={draft}
          meta={draft.meta}
          errors={fieldErrors}
          onChange={onChange}
          disabled={draft.submitted}
          handwrittenCode={draft.handwrittenCode}
        />

      </div>
    </div>
  );
}
