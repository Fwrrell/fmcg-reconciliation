import { useEffect, useRef, useState } from "react";
import { Files, FileSpreadsheet, PenLine, ScanLine } from "lucide-react";
import { SettleModal } from "./ui/settle-modal";
import { AnimatedTabs } from "./ui/animated-tabs";
import { ScanSinglePanel } from "./entri-promo/scan-single-panel";
import { ScanBulkPanel } from "./entri-promo/scan-bulk-panel";
import { ExcelImportPanel } from "./entri-promo/excel-import-panel";
import { ManualEntryPanel } from "./entri-promo/manual-entry-panel";
import { ExistingPromoConfirmModal } from "./entri-promo/ExistingPromoConfirmModal";
import { useAuthStore } from "@/store/useAuthStore";
import { usePromoStore } from "@/store/usePromoStore";
import {
  MAX_FILE_SIZE,
  detectFileMime,
  draftFieldsPatch,
  draftMetaFromProvenance,
  formValuesFromDraft,
  isDraftReady,
} from "@/lib/promo";
import {
  cancelIntakeJob,
  checkPromoCodesBeforeSubmit,
  fetchDocumentPreview,
  getApiErrorMessage,
  getIntakeJob,
  patchIntakeItem,
  runIntakeJob,
  saveIntakeDrafts,
  submitAllIntake,
  uploadPromoDocuments,
} from "@/services/promo";
import type { UploadFileItem } from "./ui/animated-file-upload";
import type {
  IntakeJob,
  IntakeJobItem,
  MasterPromo,
  Notice,
  PromoDraft,
  PromoFormField,
  PromoFormValues,
  PromoSource,
} from "@/types/promo";

type PromoMethod = "scan" | "bulk" | "excel" | "manual";

const FORM_FIELDS: PromoFormField[] = [
  "promoCode",
  "criteria",
  "promoType",
  "namaPromo",
  "periodeMonth",
  "outletName",
  "noDokumen",
  "grossAmount",
];

export default function EntriPromoModal() {
  const isOpen = usePromoStore((state) => state.isEntriPromoModalOpen);
  const closeEntriPromoModal = usePromoStore(
    (state) => state.closeEntriPromoModal,
  );
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";

  const [activeTab, setActiveTab] = useState<PromoMethod>("scan");
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<IntakeJob | null>(null);
  const [drafts, setDrafts] = useState<PromoDraft[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [processing, setProcessing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [uploaderKey, setUploaderKey] = useState(0);
  const [confirmPromos, setConfirmPromos] = useState<MasterPromo[]>([]);
  const [pendingSubmitAction, setPendingSubmitAction] = useState<"single" | "bulk" | null>(null);

  const filesRef = useRef<File[]>([]);
  const methodRef = useRef<"scan" | "bulk">("scan");
  const pendingFilesRef = useRef<UploadFileItem[]>([]);
  const flushTimerRef = useRef<number | null>(null);
  const previewCacheRef = useRef(new Map<string, string>());
  const autoDraftedJobsRef = useRef<Set<string>>(new Set());

  const toDraft = (item: IntakeJobItem): PromoDraft => {
    const file = filesRef.current[item.seq - 1];
    const values = formValuesFromDraft(item.draft);

    return {
      ...values,
      id: item.item_id,
      itemId: item.item_id,
      documentId: item.document_id,
      fileName: file?.name ?? "Dokumen",
      fileSize: file?.size ?? null,
      mimeType: file?.type || null,
      previewUrl: null,
      method: methodRef.current,
      meta: draftMetaFromProvenance(item.provenance),
      serverStatus: item.status,
      submitted: item.status === "SUBMITTED",
      error: item.last_error,
    };
  };

  const mergeServerDraft = (
    draft: PromoDraft,
    item: IntakeJobItem,
  ): PromoDraft => {
    const meta = draftMetaFromProvenance(item.provenance);
    const merged: PromoDraft = {
      ...draft,
      ...formValuesFromDraft(item.draft),
      meta,
      ppnType: draft.ppnType,
      pphRateId: draft.pphRateId,
      notes: draft.notes,
      serverStatus: item.status,
      submitted: item.status === "SUBMITTED",
      error: item.last_error,
    };

    FORM_FIELDS.forEach((field) => {
      const source = draft.meta[field]?.source;
      if (source === "manual" || source === "master") {
        (merged as unknown as Record<string, unknown>)[field] = draft[field];
        merged.meta[field] = draft.meta[field];
      }
    });

    return merged;
  };

  const applyJob = (data: IntakeJob) => {
    setDrafts((previous) =>
      data.items.map((item) => {
        const existing = previous.find((draft) => draft.itemId === item.item_id);
        if (existing) {
          return mergeServerDraft(existing, item);
        }
        return toDraft(item);
      }),
    );
  };

  useEffect(() => {
    if (!jobId) return;

    let cancelled = false;
    let timer: number | undefined;

    const tick = async () => {
      try {
        const data = await getIntakeJob(jobId);
        if (cancelled) return;

        setJob(data);
        applyJob(data);

        if (data.status === "COMPLETED") {
          if (!autoDraftedJobsRef.current.has(jobId)) {
            autoDraftedJobsRef.current.add(jobId);
            try {
              const res = await saveIntakeDrafts(jobId);
              if (!cancelled) {
                const totalCreated = (res.created ?? 0) + (res.updated ?? 0);
                if (totalCreated > 0) {
                  setNotice({
                    tone: "success",
                    message: `${totalCreated} entri disimpan sebagai draf.`,
                  });
                }
              }
            } catch {
              // Ignore background auto-draft error so job viewing is uninterrupted
            }
          }
        }

        if (data.status !== "COMPLETED" && data.status !== "CANCELLED") {
          timer = window.setTimeout(tick, 2500);
        }
      } catch (error) {
        if (!cancelled) {
          setNotice({ tone: "warning", message: getApiErrorMessage(error) });
        }
      }
    };

    tick();

    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [jobId]);

  const previewTarget =
    drafts.find((draft) => draft.id === selectedId) ?? drafts[0] ?? null;
  const previewDocumentId = previewTarget?.documentId ?? null;
  const previewItemId = previewTarget?.itemId ?? null;
  const previewUrl = previewTarget?.previewUrl ?? null;

  useEffect(() => {
    if (!previewDocumentId || !previewItemId || previewUrl) return;

    const cached = previewCacheRef.current.get(previewDocumentId);
    if (cached) {
      setDrafts((previous) =>
        previous.map((draft) =>
          draft.itemId === previewItemId
            ? { ...draft, previewUrl: cached }
            : draft,
        ),
      );
      return;
    }

    let cancelled = false;
    setPreviewLoading(true);

    fetchDocumentPreview(previewDocumentId)
      .then((url) => {
        if (cancelled) return;
        previewCacheRef.current.set(previewDocumentId, url);
        setDrafts((previous) =>
          previous.map((draft) =>
            draft.itemId === previewItemId ? { ...draft, previewUrl: url } : draft,
          ),
        );
      })
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setPreviewLoading(false);
      });

    return () => {
      cancelled = true;
      setPreviewLoading(false);
    };
  }, [previewDocumentId, previewItemId, previewUrl]);

  const updateDraft = (
    itemId: string,
    patch: Partial<PromoFormValues>,
    source: PromoSource = "manual",
  ) => {
    setDrafts((previous) =>
      previous.map((draft) => {
        if (draft.itemId !== itemId) return draft;

        const meta = { ...draft.meta };
        (Object.keys(patch) as string[]).forEach((key) => {
          if (FORM_FIELDS.includes(key as PromoFormField)) {
            meta[key as PromoFormField] = { source, confidence: 1 };
          }
        });

        return { ...draft, ...patch, meta };
      }),
    );
  };

  const uploadSingle = async (
    fileItem: UploadFileItem,
    onProgress: (progress: number) => void,
  ) => {
    const file = fileItem.rawFile;
    if (!file) throw new Error("File tidak tersedia.");
    if (!divisionId) throw new Error("Pilih divisi terlebih dahulu.");
    if (file.size > MAX_FILE_SIZE) throw new Error("Ukuran file terlalu besar.");

    const mime = await detectFileMime(file);
    if (!mime) {
      throw new Error("Format tidak valid. Gunakan PDF, JPG, PNG, atau WebP.");
    }

    filesRef.current = [file];
    methodRef.current = "scan";
    setDrafts([]);
    setSelectedId(null);
    setNotice(null);
    setProcessing(true);

    try {
      const upload = await uploadPromoDocuments([file], (percent) =>
        onProgress(Math.round(percent * 0.5)),
      );

      if (upload.rejected_files.length > 0) {
        throw new Error(upload.rejected_files[0].error);
      }

      setJobId(upload.job_id);

      if (upload.items[0]?.status === "SKIPPED_DUPLICATE") {
        setNotice({
          tone: "warning",
          message: "Dokumen ini sudah pernah diunggah. Tidak diproses ulang.",
        });
        return;
      }

      onProgress(70);
      await runIntakeJob(upload.job_id);

      const data = await getIntakeJob(upload.job_id);
      setJob(data);
      applyJob(data);
      setSelectedId(data.items[0]?.item_id ?? null);
      onProgress(100);
    } catch (error) {
      setNotice({ tone: "warning", message: getApiErrorMessage(error) });
      throw error;
    } finally {
      setProcessing(false);
    }
  };

  const flushBulk = async () => {
    const queued = pendingFilesRef.current;
    pendingFilesRef.current = [];
    if (queued.length === 0) return;

    const files = queued
      .map((item) => item.rawFile)
      .filter((file): file is File => Boolean(file));

    filesRef.current = files;
    methodRef.current = "bulk";
    setNotice(null);

    try {
      const upload = await uploadPromoDocuments(files);
      setJobId(upload.job_id);

      if (upload.rejected_files.length > 0) {
        setNotice({
          tone: "warning",
          message: `${upload.rejected_files.length} file ditolak: ${upload.rejected_files[0].error}`,
        });
      }
    } catch (error) {
      setNotice({ tone: "warning", message: getApiErrorMessage(error) });
    }
  };

  const uploadBulk = async (
    fileItem: UploadFileItem,
    onProgress: (progress: number) => void,
  ) => {
    if (!fileItem.rawFile) throw new Error("File tidak tersedia.");
    if (!divisionId) throw new Error("Pilih divisi terlebih dahulu.");

    pendingFilesRef.current.push(fileItem);
    onProgress(100);

    if (flushTimerRef.current) window.clearTimeout(flushTimerRef.current);
    flushTimerRef.current = window.setTimeout(() => {
      void flushBulk();
    }, 600);
  };

  const executeSubmitSingle = async () => {
    const draft = drafts.find((item) => item.method === "scan") ?? null;
    if (!draft || !jobId) return;

    setConfirmPromos([]);
    setPendingSubmitAction(null);
    setSubmitting(true);
    try {
      await patchIntakeItem(draft.itemId, draftFieldsPatch(draft));
      const result = await submitAllIntake(jobId);
      const data = await getIntakeJob(jobId);
      applyJob(data);

      const current = data.items.find((item) => item.item_id === draft.itemId);
      if (current?.status === "SUBMITTED") {
        setNotice({
          tone: "success",
          message: "Entri tersimpan dan masuk ke monitoring.",
        });
      } else if (result.skipped.length > 0) {
        setNotice({
          tone: "warning",
          message: `Entri ditahan: ${result.skipped[0].reason}`,
        });
      } else {
        setNotice({
          tone: "warning",
          message: "Entri belum bisa disubmit. Periksa kembali field wajib.",
        });
      }
    } catch (error) {
      setNotice({ tone: "warning", message: getApiErrorMessage(error) });
    } finally {
      setSubmitting(false);
    }
  };

  const submitSingle = async () => {
    const draft = drafts.find((item) => item.method === "scan") ?? null;
    if (!draft) return;

    if (!jobId) {
      setNotice({
        tone: "warning",
        message: "Sesi upload tidak ditemukan. Unggah ulang dokumen.",
      });
      return;
    }

    if (!isDraftReady(draft)) {
      setNotice({
        tone: "warning",
        message: "Lengkapi field wajib dan periksa nilai yang ditandai.",
      });
      return;
    }

    if (divisionId && draft.promoCode.trim()) {
      try {
        const summary = await checkPromoCodesBeforeSubmit(divisionId, [draft.promoCode.trim()]);
        if (summary.blockedReasons.length > 0) {
          setNotice({ tone: "warning", message: summary.blockedReasons[0] });
          return;
        }
        if (summary.existingPromos.length > 0) {
          setPendingSubmitAction("single");
          setConfirmPromos(summary.existingPromos);
          return;
        }
      } catch {
        // Fallback to server-side validation
      }
    }

    await executeSubmitSingle();
  };

  const executeSubmitAll = async () => {
    if (!jobId) return;

    const ready = drafts.filter(isDraftReady);
    if (ready.length === 0) return;

    setConfirmPromos([]);
    setPendingSubmitAction(null);
    setSubmitting(true);
    try {
      for (const draft of ready) {
        await patchIntakeItem(draft.itemId, draftFieldsPatch(draft));
      }

      const result = await submitAllIntake(jobId);
      applyJob(await getIntakeJob(jobId));

      if (result.submitted === 0 && result.skipped.length === 0) {
        setNotice({
          tone: "warning",
          message: "Belum ada entri yang bisa disubmit. Periksa kembali field wajib.",
        });
      } else {
        setNotice({
          tone: result.skipped.length > 0 ? "warning" : "success",
          message:
            result.skipped.length > 0
              ? `${result.submitted} entri tersimpan. ${result.skipped.length} ditahan: ${result.skipped[0].reason}`
              : `${result.submitted} entri tersimpan dan masuk ke monitoring.`,
        });
      }
    } catch (error) {
      setNotice({ tone: "warning", message: getApiErrorMessage(error) });
    } finally {
      setSubmitting(false);
    }
  };

  const submitAll = async () => {
    if (!jobId) return;

    const ready = drafts.filter(isDraftReady);
    if (ready.length === 0) return;

    if (divisionId) {
      try {
        const summary = await checkPromoCodesBeforeSubmit(
          divisionId,
          ready.map((d) => d.promoCode),
        );
        if (summary.blockedReasons.length > 0) {
          setNotice({ tone: "warning", message: summary.blockedReasons[0] });
          return;
        }
        if (summary.existingPromos.length > 0) {
          setPendingSubmitAction("bulk");
          setConfirmPromos(summary.existingPromos);
          return;
        }
      } catch {
        // Fallback to server-side validation
      }
    }

    await executeSubmitAll();
  };

  const runPending = async () => {
    if (!jobId) return;
    try {
      await runIntakeJob(jobId);
      const data = await getIntakeJob(jobId);
      setJob(data);
      applyJob(data);
    } catch (error) {
      setNotice({ tone: "warning", message: getApiErrorMessage(error) });
    }
  };

  const cancelJob = async () => {
    if (!jobId) return;
    try {
      await cancelIntakeJob(jobId);
      const data = await getIntakeJob(jobId);
      setJob(data);
      applyJob(data);
      setNotice({ tone: "info", message: "Job dibatalkan." });
    } catch (error) {
      setNotice({ tone: "warning", message: getApiErrorMessage(error) });
    }
  };

  const resetSingle = () => {
    setDrafts((previous) => previous.filter((draft) => draft.method !== "scan"));
    setSelectedId(null);
    setNotice(null);
    setUploaderKey((key) => key + 1);

    if (drafts[0]?.previewUrl) URL.revokeObjectURL(drafts[0].previewUrl);
  };

  const resetAll = () => {
    drafts.forEach((draft) => {
      if (draft.previewUrl) URL.revokeObjectURL(draft.previewUrl);
    });

    previewCacheRef.current.clear();
    autoDraftedJobsRef.current.clear();
    pendingFilesRef.current = [];
    filesRef.current = [];
    setJobId(null);
    setJob(null);
    setDrafts([]);
    setSelectedId(null);
    setNotice(null);
    setConfirmPromos([]);
    setPendingSubmitAction(null);
    setActiveTab("scan");
    setUploaderKey((key) => key + 1);
  };

  const handleClose = () => {
    const unsaved = drafts.filter(
      (draft) => !draft.submitted && draft.serverStatus !== "SUBMITTED",
    ).length;

    if (unsaved > 0 && !window.confirm(
      `Masih ada ${unsaved} entri yang belum disimpan. Tutup tetap?`,
    )) {
      return;
    }

    resetAll();
    closeEntriPromoModal();
  };

  const singleDraft =
    drafts.find((draft) => draft.method === "scan") ?? null;
  const bulkDrafts = drafts.filter((draft) => draft.method === "bulk");
  const progress = job
    ? {
        total: job.progress.total,
        done: job.progress.done,
        pending: job.progress.pending,
        failed: job.progress.failed,
      }
    : null;

  const tabs = [
    {
      id: "scan",
      label: "Scan PDF",
      icon: <ScanLine className="h-3.5 w-3.5" />,
      content: (
        <ScanSinglePanel
          draft={singleDraft}
          divisionId={divisionId}
          uploaderKey={uploaderKey}
          notice={notice}
          isProcessing={processing}
          isSubmitting={submitting}
          isPreviewLoading={previewLoading}
          onUpload={uploadSingle}
          onFileRemove={resetSingle}
          onDraftChange={(patch, source) => {
            if (singleDraft) updateDraft(singleDraft.itemId, patch, source);
          }}
          onReset={resetSingle}
          onSubmit={submitSingle}
        />
      ),
    },
    {
      id: "bulk",
      label: "Tambah Banyak",
      icon: <Files className="h-3.5 w-3.5" />,
      badge: bulkDrafts.length > 0 ? bulkDrafts.length : undefined,
      content: (
        <ScanBulkPanel
          drafts={bulkDrafts}
          selectedId={selectedId}
          divisionId={divisionId}
          uploaderKey={uploaderKey}
          notice={notice}
          jobProgress={progress}
          isProcessing={Boolean(job && job.progress.pending > 0)}
          isSubmitting={submitting}
          isPreviewLoading={previewLoading}
          onUpload={uploadBulk}
          onFileRemove={() => undefined}
          onSelect={setSelectedId}
          onDraftChange={updateDraft}
          onSubmitAll={submitAll}
          onRunPending={runPending}
          onCancel={cancelJob}
        />
      ),
    },
    {
      id: "excel",
      label: "Input Excel",
      icon: <FileSpreadsheet className="h-3.5 w-3.5" />,
      content: (
        <ExcelImportPanel
          divisionId={divisionId}
          onClose={() => {
            resetAll();
            closeEntriPromoModal();
          }}
        />
      ),
    },
    {
      id: "manual",
      label: "Input Manual",
      icon: <PenLine className="h-3.5 w-3.5" />,
      content: (
        <ManualEntryPanel
          divisionId={divisionId}
          onSaved={(message) => setNotice({ tone: "success", message })}
        />
      ),
    },
  ];

  return (
    <>
      <SettleModal
        open={isOpen}
        onClose={handleClose}
        title="Entri Promo"
        description="Catat klaim promosi lewat scan PDF, tambah banyak, input Excel, atau input manual."
        size="xl"
        closeOnBackdrop={false}
      >
        <AnimatedTabs
          tabs={tabs}
          activeTab={activeTab}
          onChange={(tabId) => {
            setActiveTab(tabId as PromoMethod);
            setNotice(null);
          }}
          fullWidth
        />
      </SettleModal>

      <ExistingPromoConfirmModal
        open={confirmPromos.length > 0}
        promos={confirmPromos}
        submitting={submitting}
        onCancel={() => {
          setConfirmPromos([]);
          setPendingSubmitAction(null);
        }}
        onConfirm={() => {
          if (pendingSubmitAction === "single") {
            void executeSubmitSingle();
          } else {
            void executeSubmitAll();
          }
        }}
      />
    </>
  );
}
