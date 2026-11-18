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

const pill = "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[10px]";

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

      <div className="rounded-xl border border-line bg-panel p-4">
        <div className="mb-3 flex items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-ink-12 text-ink-1">
            <Layers className="h-4 w-4" />
          </div>
          <div>
            <p className="text-sm text-ink-12">Scan AI Bulk · massal</p>
            <p className="mt-0.5 text-xs text-ink-11">
              Tiap dokumen jadi satu draf yang dikurasi sendiri.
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
              className={cn(pill, "bg-ink-2 text-ink-11")}
            >
              <rule.Icon className="h-3 w-3 text-ink-10" />
              {rule.label}
            </span>
          ))}
        </div>

        {jobProgress && (
          <div className="mt-4 rounded-lg bg-ink-2 p-3">
            <div className="flex items-center justify-between text-[11px] text-ink-11">
              <span className="inline-flex items-center gap-1.5">
                {isProcessing && (
                  <Loader2 className="h-3 w-3 animate-spin text-ink-10" />
                )}
                <span className="tabular">
                  {jobProgress.done} dari {jobProgress.total}
                </span>
                <span>dokumen selesai</span>
                {jobProgress.failed > 0 && (
                  <span className="text-[var(--status-rejected-text)]">
                    · {jobProgress.failed} gagal
                  </span>
                )}
              </span>
              {pendingCount > 0 && <span>{pendingCount} menunggu</span>}
            </div>
            <div
              className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink-4"
              role="progressbar"
              aria-valuenow={
                jobProgress.total > 0
                  ? Math.round(
                      ((jobProgress.done + jobProgress.failed) /
                        jobProgress.total) *
                        100,
                    )
                  : 0
              }
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div
                className="h-full rounded-full bg-ink-12 transition-[width] duration-300 ease-out"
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
            <span className={cn(pill, "border border-line bg-panel text-ink-11")}>
              {drafts.length} draf
            </span>
            <span
              className={cn(
                pill,
                "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]",
              )}
            >
              {readyCount} siap
            </span>
            <span
              className={cn(
                pill,
                "bg-[var(--status-review-tint)] text-[var(--status-review-text)]",
              )}
            >
              {heldCount} perlu dicek
            </span>
            {submittedCount > 0 && (
              <span className={cn(pill, "bg-ink-2 text-ink-11")}>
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
                    "min-w-55 shrink-0 rounded-lg p-3 text-left transition-colors duration-150 ease-out focus-ring",
                    isSelected
                      ? "border border-line bg-panel ring-1 ring-ink-12"
                      : "bg-ink-2 hover:bg-ink-3",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="tabular font-mono text-[10px] text-ink-10">
                      #{String(index + 1).padStart(2, "0")}
                    </span>
                    <DraftStatusBadge status={getDraftStatus(draft)} />
                  </div>
                  <p
                    className="mt-1.5 truncate text-xs text-ink-12"
                    title={draft.fileName}
                  >
                    {draft.fileName}
                  </p>
                  <div className="mt-1 flex items-center justify-between gap-2 text-[11px]">
                    <span className="truncate text-ink-11">
                      {draft.promoCode || "belum ada kode"}
                    </span>
                    <span
                      className={cn(
                        "tabular shrink-0",
                        confidence <= 0
                          ? "text-ink-10"
                          : confidence < LOW_CONFIDENCE_THRESHOLD
                            ? "text-[var(--status-review-text)]"
                            : "text-[var(--status-approved-text)]",
                      )}
                    >
                      {/* No measurement is a dash, not a fake 0%. */}
                      {confidence > 0 ? formatConfidence(confidence) : "–"}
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
            <div className="mt-4 rounded-xl bg-ink-2 p-8 text-center text-xs text-ink-11">
              Pilih salah satu draf untuk mulai kurasi.
            </div>
          )}

          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-panel px-4 py-3">
            <p className="text-[11px] leading-relaxed text-ink-11">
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
                  Menyimpan…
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
