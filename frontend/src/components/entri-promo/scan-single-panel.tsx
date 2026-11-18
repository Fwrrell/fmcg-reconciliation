import { ArrowLeft, Loader2, ScanLine } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  AnimatedFileUpload,
  type UploadFileItem,
} from "@/components/ui/animated-file-upload";
import {
  ACCEPTED_FILE_TYPES,
  MAX_FILE_SIZE,
  getMissingFields,
  isDraftReady,
} from "@/lib/promo";
import { CurationSplitView } from "./curation-split-view";
import { MakerCheckerNote, NoticeBanner } from "./draft-badges";
import type {
  Notice,
  PromoDraft,
  PromoFormValues,
  PromoSource,
} from "@/types/promo";

interface ScanSinglePanelProps {
  draft: PromoDraft | null;
  divisionId: string;
  uploaderKey: number;
  notice: Notice | null;
  isProcessing: boolean;
  isSubmitting: boolean;
  isPreviewLoading: boolean;
  onUpload: (
    file: UploadFileItem,
    onProgress: (progress: number) => void,
  ) => Promise<void>;
  onFileRemove: (file: UploadFileItem) => void;
  onDraftChange: (
    patch: Partial<PromoFormValues>,
    source?: PromoSource,
  ) => void;
  onReset: () => void;
  onSubmit: () => void;
}

/** Same silhouette as the loaded form, so the panel does not jump when it lands. */
function ScanningSkeleton() {
  return (
    <div
      className="grid gap-4 lg:grid-cols-[minmax(0,0.92fr)_minmax(0,1.08fr)]"
      role="status"
      aria-live="polite"
    >
      <div className="rounded-xl bg-ink-2 p-3">
        <div className="h-4 w-40 animate-pulse rounded-sm bg-ink-4" />
        <div className="mt-3 h-90 animate-pulse rounded-lg bg-ink-3" />
      </div>
      <div className="rounded-xl border border-line bg-panel p-4">
        <p className="flex items-center gap-2 text-xs text-ink-11">
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
          Membaca dokumen, biasanya 3–10 detik.
        </p>
        <div className="mt-4 space-y-3">
          {[0, 1, 2, 3].map((row) => (
            <div key={row} className="space-y-1.5">
              <div className="h-3 w-24 animate-pulse rounded-sm bg-ink-3" />
              <div className="h-11 animate-pulse rounded-lg bg-ink-2" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function ScanSinglePanel({
  draft,
  divisionId,
  uploaderKey,
  notice,
  isProcessing,
  isSubmitting,
  isPreviewLoading,
  onUpload,
  onFileRemove,
  onDraftChange,
  onReset,
  onSubmit,
}: ScanSinglePanelProps) {
  if (!draft) {
    return (
      <div>
        <NoticeBanner notice={notice} />

        <div className="mb-4 flex items-center gap-3 rounded-xl border border-line bg-panel p-4">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-ink-12 text-ink-1">
            <ScanLine className="h-4 w-4" />
          </div>
          <div>
            <p className="text-sm text-ink-12">Scan AI · satu dokumen</p>
            <p className="mt-0.5 text-xs text-ink-11">
              Hasil scan masuk sebagai draf, bukan langsung ke tabel utama.
            </p>
          </div>
        </div>

        {isProcessing ? (
          <ScanningSkeleton />
        ) : (
          <AnimatedFileUpload
            key={uploaderKey}
            multiple={false}
            maxFiles={1}
            accept={ACCEPTED_FILE_TYPES}
            maxSize={MAX_FILE_SIZE}
            dropTitle="Upload scan Kwitansi ke sini"
            dropSubtitle="Format diterima PDF, JPG, JPEG, PNG, atau WebP"
            uploadHandler={onUpload}
            onFileRemove={onFileRemove}
          />
        )}

        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <div className="rounded-xl border border-line bg-panel p-3.5">
            <p className="text-[11px] text-ink-10">Format nama file</p>
            <p className="mt-1.5 font-mono text-xs text-ink-12">
              &lt;kode&gt; &lt;kriteria&gt;.pdf
            </p>
            <p className="mt-1 text-[11px] text-ink-10">
              Contoh: MT20826207 RAFAKSI.pdf
            </p>
          </div>
          <MakerCheckerNote />
        </div>
      </div>
    );
  }

  const missingFields = getMissingFields(draft);
  const ready = isDraftReady(draft);

  return (
    <div>
      <NoticeBanner notice={notice} />

      <div className="mb-3">
        <Button
          variant="ghost"
          size="sm"
          leftIcon={<ArrowLeft className="h-3.5 w-3.5" />}
          onClick={onReset}
          disabled={isSubmitting}
        >
          Ganti dokumen
        </Button>
      </div>

      <CurationSplitView
        draft={draft}
        divisionId={divisionId}
        isPreviewLoading={isPreviewLoading}
        onChange={onDraftChange}
        showErrors={isSubmitting}
      />

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-panel px-4 py-3">
        <p className="min-w-0 text-[11px] leading-relaxed text-ink-11">
          {draft.submitted
            ? "Entri sudah tersimpan dan masuk ke monitoring."
            : ready
              ? "Semua field wajib terisi. Entri siap disimpan."
              : `Field belum lengkap: ${missingFields.join(", ") || "periksa keyakinan field"}.`}
        </p>
        <Button
          size="sm"
          variant="primary"
          disabled={!ready || draft.submitted || isSubmitting}
          onClick={onSubmit}
        >
          {isSubmitting ? (
            <>
              <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
              Menyimpan…
            </>
          ) : draft.submitted ? (
            "Tersimpan"
          ) : (
            "Simpan Entri"
          )}
        </Button>
      </div>
    </div>
  );
}
