import {
  ArrowLeft,
  ScanLine,
} from "lucide-react";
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
  PromoFormField,
  PromoFormValues,
} from "@/types/promo";

interface ScanSinglePanelProps {
  draft: PromoDraft | null;
  uploaderKey: number;
  notice: Notice | null;
  onUpload: (
    file: UploadFileItem,
    onProgress: (progress: number) => void,
  ) => Promise<void>;
  onFilesSelected?: (files: File[]) => void;
  onFileRemove: (file: UploadFileItem) => void;
  onDraftChange: (
    patch: Partial<PromoFormValues>,
    manualFields?: PromoFormField[],
  ) => void;
  onReset: () => void;
  onSubmit: () => void;
}

export function ScanSinglePanel({
  draft,
  uploaderKey,
  notice,
  onUpload,
  onFilesSelected,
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

        <AnimatedFileUpload
          key={uploaderKey}
          multiple={false}
          maxFiles={1}
          accept={ACCEPTED_FILE_TYPES}
          maxSize={MAX_FILE_SIZE}
          dropTitle="Upload scan Kwitansi ke sini"
          dropSubtitle="Format diterima PDF, JPG, JPEG, PNG, atau  WebP"
          uploadHandler={onUpload}
          onFilesSelected={onFilesSelected}
          onFileRemove={onFileRemove}
        />

        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-3.5">
            <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
              Format nama file
            </p>
            <p className="mt-1.5 font-mono text-xs text-slate-700">
              &lt;kode&gt; &lt;kriteria&gt;.pdf
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              Contoh: PRM-2026-001 RAFAKSI.jpg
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
          >
            Ganti dokumen
          </Button>
        </div>
      </div>

      <CurationSplitView draft={draft} onChange={onDraftChange} />

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3">
        <p className="text-[11px] leading-relaxed text-slate-500">
          {draft.submitted
            ? "Entri sudah ditandai tersimpan pada sesi ini."
            : ready
              ? "Semua field valid. Entri siap disimpan."
              : `Field belum lengkap: ${missingFields.join(", ") || "periksa keyakinan field"}.`}
        </p>
        <Button
          size="sm"
          variant="primary"
          disabled={!ready || draft.submitted}
          onClick={onSubmit}
        >
          {draft.submitted ? "Tersimpan" : "Simpan Entri"}
        </Button>
      </div>
    </div>
  );
}
