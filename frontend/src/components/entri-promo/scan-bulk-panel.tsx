import { Files, HardDrive, Layers, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  AnimatedFileUpload,
  type UploadFileItem,
} from "@/components/ui/animated-file-upload";
import { cn } from "@/lib/utils";
import {
  ACCEPTED_FILE_TYPES,
  LOW_CONFIDENCE_THRESHOLD,
  MAX_BULK_FILES,
  MAX_FILE_SIZE,
  formatConfidence,
  formatFileSize,
  getDraftConfidence,
  getDraftStatus,
  isDraftReady,
} from "@/lib/promo";
import { CurationSplitView } from "./curation-split-view";
import { DraftStatusBadge, NoticeBanner } from "./draft-badges";
import type {
  Notice,
  PromoDraft,
  PromoFormValues,
  PromoSource,
} from "@/types/promo";

export interface JobProgress {
  total: number;
  done: number;
  pending: number;
  failed: number;
}

interface ScanBulkPanelProps {
  drafts: PromoDraft[];
  selectedId: string | null;
  divisionId: string;
  uploaderKey: number;
  notice: Notice | null;
  jobProgress: JobProgress | null;
  isProcessing: boolean;
  isSubmitting: boolean;
  isPreviewLoading: boolean;
  onUpload: (
    file: UploadFileItem,
    onProgress: (progress: number) => void,
  ) => Promise<void>;
  onFileRemove: (file: UploadFileItem) => void;
  onSelect: (id: string) => void;
  onDraftChange: (
    id: string,
    patch: Partial<PromoFormValues>,
    source?: PromoSource,
  ) => void;
  onSubmitAll: () => void;
  onRunPending: () => void;
  onCancel: () => void;
}

const rules = [
  { Icon: Files, label: `Maks ${MAX_BULK_FILES} file per job` },
  { Icon: HardDrive, label: `Maks ${formatFileSize(MAX_FILE_SIZE)} / file` },
];

export function ScanBulkPanel({
  drafts,
  selectedId,
  divisionId,
  uploaderKey,
  notice,
  jobProgress,
  isProcessing,
  isSubmitting,
  isPreviewLoading,
  onUpload,
  onFileRemove,
  onSelect,
  onDraftChange,
  onSubmitAll,
  onRunPending,
  onCancel,
}: ScanBulkPanelProps) {
  const selectedDraft =
    drafts.find((draft) => draft.id === selectedId) ?? drafts[0] ?? null;
  const readyCount = drafts.filter(isDraftReady).length;
  const submittedCount = drafts.filter((draft) => draft.submitted).length;
  const heldCount = drafts.filter(
    (draft) => !draft.submitted && !isDraftReady(draft),
  ).length;
  const pendingCount = jobProgress?.pending ?? 0;

  return (
    <div>
      <NoticeBanner notice={notice} />

      <div className="rounded-2xl border border-slate-200 bg-white p-4">
        <div className="mb-3 flex items-center gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-900 text-white">
            <Layers className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold text-slate-900">
              Scan AI Bulk · massal
            </p>
          </div>
        </div>

        <AnimatedFileUpload
          key={uploaderKey}
          multiple
          maxFiles={MAX_BULK_FILES}
          accept={ACCEPTED_FILE_TYPES}
          maxSize={MAX_FILE_SIZE}
          variant="compact"
          dropTitle="Upload banyak kwitansi ke sini"
          dropSubtitle="atau pilih beberapa file"
          uploadHandler={onUpload}
          onFileRemove={onFileRemove}
        />

        <div className="mt-3 flex flex-wrap gap-2">
          {rules.map((rule) => (
            <span
              key={rule.label}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[10px] font-medium text-slate-600"
            >
              <rule.Icon className="h-3 w-3 text-slate-400" />
              {rule.label}
            </span>
          ))}
        </div>

        {jobProgress && (
          <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center justify-between text-[11px] text-slate-600">
              <span className="inline-flex items-center gap-1.5">
                {isProcessing && (
                  <Loader2 className="h-3 w-3 animate-spin text-slate-400" />
                )}
                {jobProgress.done} dari {jobProgress.total} dokumen selesai
                {jobProgress.failed > 0 && ` · ${jobProgress.failed} gagal`}
              </span>
              {pendingCount > 0 && (
                <span>{pendingCount} menunggu</span>
              )}
            </div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full rounded-full bg-slate-900 transition-all"
                style={{
                  width: `${
                    jobProgress.total > 0
                      ? Math.round(
                          ((jobProgress.done + jobProgress.failed) /
                            jobProgress.total) *
                            100,
                        )
                      : 0
                  }%`,
                }}
              />
            </div>

            {pendingCount > 0 && (
              <div className="mt-2 flex items-center gap-2">
                <Button size="sm" variant="outline" onClick={onRunPending}>
                  Proses sekarang
                </Button>
                <Button size="sm" variant="ghost" onClick={onCancel}>
                  Batalkan
                </Button>
              </div>
            )}
          </div>
        )}
      </div>

      {drafts.length > 0 && (
        <>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <span className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[10px] font-medium text-slate-600">
              {drafts.length} draf
            </span>
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[10px] font-medium text-emerald-700">
              {readyCount} siap
            </span>
            <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-[10px] font-medium text-amber-700">
              {heldCount} perlu dicek
            </span>
            {submittedCount > 0 && (
              <span className="rounded-full border border-slate-200 bg-slate-100 px-2.5 py-1 text-[10px] font-medium text-slate-600">
                {submittedCount} tersimpan
              </span>
            )}
          </div>

          <div className="mt-3 flex gap-2 overflow-x-auto pb-1">
            {drafts.map((draft, index) => {
              const confidence = getDraftConfidence(draft);
              const isSelected = selectedDraft?.id === draft.id;

              return (
                <button
                  key={draft.id}
                  type="button"
                  aria-pressed={isSelected}
                  onClick={() => onSelect(draft.id)}
                  className={cn(
                    "min-w-55 shrink-0 rounded-xl border p-3 text-left transition-colors focus-ring",
                    isSelected
                      ? "border-slate-900 bg-white shadow-sm"
                      : "border-slate-200 bg-white hover:border-slate-300",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[10px] text-slate-400">
                      #{String(index + 1).padStart(2, "0")}
                    </span>
                    <DraftStatusBadge status={getDraftStatus(draft)} />
                  </div>
                  <p className="mt-1.5 truncate text-xs font-medium text-slate-800">
                    {draft.fileName}
                  </p>
                  <div className="mt-1 flex items-center justify-between gap-2 text-[11px]">
                    <span className="truncate text-slate-500">
                      {draft.promoCode || "belum ada kode"}
                    </span>
                    <span
                      className={cn(
                        "shrink-0 font-medium",
                        confidence < LOW_CONFIDENCE_THRESHOLD
                          ? "text-amber-600"
                          : "text-emerald-600",
                      )}
                    >
                      {confidence > 0 ? formatConfidence(confidence) : "0%"}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>

          {selectedDraft ? (
            <div className="mt-4">
              <CurationSplitView
                key={selectedDraft.id}
                draft={selectedDraft}
                divisionId={divisionId}
                isPreviewLoading={isPreviewLoading}
                onChange={(patch, source) =>
                  onDraftChange(selectedDraft.id, patch, source)
                }
                showErrors={isSubmitting}
              />
            </div>
          ) : (
            <div className="mt-4 rounded-2xl border border-dashed border-slate-300 bg-slate-50 p-8 text-center text-xs text-slate-500">
              Pilih salah satu draf untuk mulai kurasi.
            </div>
          )}

          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3">
            <p className="text-[11px] leading-relaxed text-slate-500">
              Submit All hanya menyimpan baris yang lengkap.{" "}
              {heldCount > 0
                ? `${heldCount} baris ditahan karena belum lengkap atau keyakinan di bawah ${Math.round(LOW_CONFIDENCE_THRESHOLD * 100)}%.`
                : "Semua baris siap disimpan."}
            </p>
            <Button
              size="sm"
              variant="primary"
              disabled={readyCount === 0 || isSubmitting}
              onClick={onSubmitAll}
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                  Menyimpan...
                </>
              ) : (
                `Submit All (${readyCount})`
              )}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
