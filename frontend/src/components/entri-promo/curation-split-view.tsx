import { AlertTriangle, CheckCircle2, FileText } from "lucide-react";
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
    if (draft.pphAmount.trim() === "" || parseNumericInput(draft.pphAmount) < 0) {
      fieldErrors.pphAmount = "Nominal PPh wajib diisi (isi 0 jika tidak ada PPh).";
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
        <div className="rounded-xl bg-ink-2 p-3">
          <div className="flex items-start justify-between gap-2">
            <div className="flex min-w-0 items-start gap-2">
              <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line bg-panel text-ink-11">
                <FileText className="h-4 w-4" />
              </div>
              <div className="min-w-0">
                <p className="truncate text-xs text-ink-12" title={draft.fileName}>
                  {draft.fileName}
                </p>
                <p className="mt-0.5 text-[11px] text-ink-10">
                  {describeFile(draft)}
                </p>
              </div>
            </div>
            <DraftStatusBadge status={getDraftStatus(draft)} />
          </div>

          <div className="relative mt-3 overflow-hidden rounded-lg bg-panel">
            {isPreviewLoading ? (
              <div
                className="h-90 animate-pulse bg-ink-3"
                role="status"
                aria-label="Memuat pratinjau dokumen"
              />
            ) : draft.previewUrl ? (
              <img
                src={draft.previewUrl}
                alt={`Pratinjau ${draft.fileName}`}
                className="max-h-90 w-full object-contain"
              />
            ) : (
              <div className="flex h-60 items-center justify-center px-6 text-center text-xs text-ink-10">
                Pratinjau dokumen tidak tersedia. Field di kanan tetap bisa diisi
                dari dokumen asli.
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-line bg-panel p-4">
        {draft.submitted && (
          <div className="mb-4 rounded-lg bg-[var(--status-approved-tint)] p-3">
            <p className="flex items-center gap-1.5 text-xs text-[var(--status-approved-text)]">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Entri berhasil disimpan
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-[var(--status-approved-text)]">
              {draft.promoCode || "–"} ·{" "}
              <span className="tabular">
                {formatRupiah(parseNumericInput(draft.grossAmount))}
              </span>{" "}
              · status SUBMITTED. Data sudah masuk ke halaman Monitoring.
            </p>
          </div>
        )}

        {!draft.submitted && isLowConfidence && (
          <div
            role="alert"
            className="mb-4 flex items-start gap-2 rounded-lg bg-[var(--status-review-tint)] p-3 text-xs text-[var(--status-review-text)]"
          >
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>
              {missingFields.length > 0
                ? `Lengkapi field berikut sebelum submit: ${missingFields.join(", ")}.`
                : `Keyakinan draf ${formatConfidence(confidence)} masih di bawah ambang 75%. Periksa kembali nilai yang bertanda.`}
            </span>
          </div>
        )}

        {draft.error && (
          <div
            role="alert"
            className="mb-4 rounded-lg bg-[var(--status-rejected-tint)] p-3 text-xs text-[var(--status-rejected-text)]"
          >
            {draft.error}
          </div>
        )}

        <div className="mb-4 flex items-end justify-between gap-2">
          <div>
            <p className="text-sm text-ink-12">Form hasil scan</p>
            <p className="mt-0.5 text-[11px] text-ink-10">
              Disimpan sebagai draf · tidak langsung masuk tabel utama
            </p>
          </div>
          <div className="text-right">
            <p className="text-[11px] text-ink-10">Keyakinan AI</p>
            {/* No measurement is not zero: show a dash, never a fake 0%. */}
            <p
              className={cn(
                "tabular text-sm",
                missingFields.length > 0
                  ? "text-ink-10"
                  : isLowConfidence
                    ? "text-[var(--status-review-text)]"
                    : "text-[var(--status-approved-text)]",
              )}
            >
              {missingFields.length > 0 ? "–" : formatConfidence(confidence)}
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
