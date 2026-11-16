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

        <div className="mb-4 flex items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-900 text-white">
            <ScanLine className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold text-slate-900">
              Scan AI · satu dokumen
            </p>
          </div>
        </div>

        {isProcessing ? (
          <div className="flex flex-col items-center gap-3 rounded-2xl border border-slate-200 bg-white p-10 text-center">
            <Loader2 className="h-5 w-5 animate-spin text-slate-400" />
            <p className="text-sm font-medium text-slate-700">
              Menganalisis dokumen...
            </p>
            <p className="text-xs text-slate-500">
              Biasanya 3–10 detik. Anda boleh menunggu di halaman ini.
            </p>
          </div>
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
          <div className="rounded-xl border border-slate-200 bg-white p-3.5">
            <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
              Format nama file
            </p>
            <p className="mt-1.5 font-mono text-xs text-slate-700">
              &lt;kode&gt; &lt;kriteria&gt;.pdf
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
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

      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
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
      </div>

      <CurationSplitView
        draft={draft}
        divisionId={divisionId}
        isPreviewLoading={isPreviewLoading}
        onChange={onDraftChange}
        showErrors={isSubmitting}
      />

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3">
        <div className="min-w-0">
          <p className="text-[11px] leading-relaxed text-slate-500">
            {draft.submitted
              ? "Entri sudah tersimpan dan masuk ke monitoring."
              : ready
                ? "Semua field wajib terisi. Entri siap disimpan."
                : `Field belum lengkap: ${missingFields.join(", ") || "periksa keyakinan field"}.`}
          </p>
          {notice && (
            <p
              className={
                notice.tone === "success"
                  ? "mt-1 text-[11px] font-medium text-emerald-700"
                  : notice.tone === "warning"
                    ? "mt-1 text-[11px] font-medium text-amber-700"
                    : "mt-1 text-[11px] font-medium text-sky-700"
              }
            >
              {notice.message}
            </p>
          )}
        </div>
        <Button
          size="sm"
          variant="primary"
          disabled={!ready || draft.submitted || isSubmitting}
          onClick={onSubmit}
        >
          {isSubmitting ? (
            <>
              <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
              Menyimpan...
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
