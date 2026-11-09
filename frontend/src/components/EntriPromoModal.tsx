import { useRef, useState } from "react";
import { Files, PenLine, ScanLine } from "lucide-react";
import { SettleModal } from "./ui/settle-modal";
import { AnimatedTabs } from "./ui/animated-tabs";
import { ScanSinglePanel } from "./entri-promo/scan-single-panel";
import { ScanBulkPanel } from "./entri-promo/scan-bulk-panel";
import { ManualEntryPanel } from "./entri-promo/manual-entry-panel";
import { usePromoStore } from "@/store/usePromoStore";
import {
  applyDraftPatch,
  detectFileMime,
  isDraftReady,
  parsePromoFileName,
  sha256File,
} from "@/lib/promo";
import type { UploadFileItem } from "./ui/animated-file-upload";
import type {
  Notice,
  PromoDraft,
  PromoFormField,
  PromoFormValues,
} from "@/types/promo";

type PromoMethod = "scan" | "bulk" | "manual";

export default function EntriPromoModal() {
  const isOpen = usePromoStore((state) => state.isEntriPromoModalOpen);
  const closeEntriPromoModal = usePromoStore(
    (state) => state.closeEntriPromoModal,
  );

  const [activeTab, setActiveTab] = useState<PromoMethod>("scan");
  const [singleDraft, setSingleDraft] = useState<PromoDraft | null>(null);
  const [bulkDrafts, setBulkDrafts] = useState<PromoDraft[]>([]);
  const [selectedBulkId, setSelectedBulkId] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [uploaderKey, setUploaderKey] = useState(0);

  const hashesRef = useRef(new Map<string, string>());
  const pendingHashesRef = useRef(new Set<string>());
  const sessionRef = useRef(0);

  const releaseHash = (draft: PromoDraft) => {
    if (hashesRef.current.get(draft.sha256) === draft.id) {
      hashesRef.current.delete(draft.sha256);
    }
  };

  const buildDraft = async (
    fileItem: UploadFileItem,
    method: "scan" | "bulk",
  ): Promise<PromoDraft> => {
    const rawFile = fileItem.rawFile;
    if (!rawFile) throw new Error("File tidak tersedia.");

    const mimeType = await detectFileMime(rawFile);
    if (!mimeType) {
      throw new Error(
        "Format tidak valid. Gunakan PDF, JPG, JPEG, PNG, atau WebP.",
      );
    }

    const hash = await sha256File(rawFile);
    if (hashesRef.current.has(hash) || pendingHashesRef.current.has(hash)) {
      throw new Error("SKIPPED_DUPLICATE · File yang sama sudah di upload.");
    }

    pendingHashesRef.current.add(hash);

    try {
      const parsed = parsePromoFileName(rawFile.name);
      const draft: PromoDraft = {
        id: fileItem.id,
        fileName: rawFile.name,
        fileSize: rawFile.size,
        mimeType,
        sha256: hash,
        previewUrl: URL.createObjectURL(rawFile),
        method,
        promoCode: parsed.code,
        criteria: parsed.criteria,
        promoType: "",
        grossAmount: "",
        useTax: false,
        taxRate: "11",
        notes: "",
        meta: {
          promoCode: {
            source: "file_name",
            confidence: parsed.code ? 1 : 0,
          },
          criteria: {
            source: "file_name",
            confidence: parsed.criteria ? 1 : 0,
          },
          promoType: { source: "ai", confidence: 0 },
          grossAmount: { source: "ai", confidence: 0 },
        },
        submitted: false,
      };

      hashesRef.current.set(hash, draft.id);
      return draft;
    } finally {
      pendingHashesRef.current.delete(hash);
    }
  };

  const handleSingleUpload = async (
    fileItem: UploadFileItem,
    onProgress: (progress: number) => void,
  ) => {
    const session = sessionRef.current;
    onProgress(15);
    const draft = await buildDraft(fileItem, "scan");

    if (session !== sessionRef.current) {
      if (draft.previewUrl) URL.revokeObjectURL(draft.previewUrl);
      releaseHash(draft);
      return;
    }

    onProgress(90);

    setSingleDraft((current) => {
      if (current?.previewUrl) URL.revokeObjectURL(current.previewUrl);
      if (current) releaseHash(current);
      return draft;
    });

    setNotice(null);
    onProgress(100);
  };

  const handleBulkUpload = async (
    fileItem: UploadFileItem,
    onProgress: (progress: number) => void,
  ) => {
    const session = sessionRef.current;
    onProgress(15);
    const draft = await buildDraft(fileItem, "bulk");

    if (session !== sessionRef.current) {
      if (draft.previewUrl) URL.revokeObjectURL(draft.previewUrl);
      releaseHash(draft);
      return;
    }

    onProgress(90);

    setBulkDrafts((current) => [...current, draft]);
    setSelectedBulkId((current) => current ?? draft.id);
    setNotice(null);
    onProgress(100);
  };

  const removeDraft = (draft: PromoDraft) => {
    if (draft.previewUrl) URL.revokeObjectURL(draft.previewUrl);
    releaseHash(draft);
  };

  const clearSingleDraft = () => {
    if (!singleDraft) return;

    removeDraft(singleDraft);
    setSingleDraft(null);
    setNotice(null);
    setUploaderKey((key) => key + 1);
  };

  const handleFileRemove = (fileItem: UploadFileItem) => {
    if (singleDraft?.id === fileItem.id) {
      removeDraft(singleDraft);
      setSingleDraft(null);
      setNotice(null);
      return;
    }

    const draft = bulkDrafts.find((item) => item.id === fileItem.id);
    if (!draft) return;

    removeDraft(draft);
    const nextDrafts = bulkDrafts.filter((item) => item.id !== draft.id);
    setBulkDrafts(nextDrafts);
    setSelectedBulkId((selected) =>
      selected === draft.id ? (nextDrafts[0]?.id ?? null) : selected,
    );
    setNotice(null);
  };

  const handleSingleDraftChange = (
    patch: Partial<PromoFormValues>,
    manualFields?: PromoFormField[],
  ) => {
    setSingleDraft((current) =>
      current ? applyDraftPatch(current, patch, manualFields) : current,
    );
  };

  const handleBulkDraftChange = (
    id: string,
    patch: Partial<PromoFormValues>,
    manualFields?: PromoFormField[],
  ) => {
    setBulkDrafts((current) =>
      current.map((draft) =>
        draft.id === id ? applyDraftPatch(draft, patch, manualFields) : draft,
      ),
    );
  };

  const handleSubmitSingle = () => {
    if (!singleDraft || !isDraftReady(singleDraft)) return;

    setSingleDraft({ ...singleDraft, submitted: true });
    setNotice({
      tone: "success",
      message: "Entri lolos validasi dan ditandai tersimpan pada sesi ini.",
    });
  };

  const handleSubmitAll = () => {
    const eligible = bulkDrafts.filter(isDraftReady);
    if (eligible.length === 0) return;

    const heldCount = bulkDrafts.filter(
      (draft) => !draft.submitted && !isDraftReady(draft),
    ).length;

    setBulkDrafts((current) =>
      current.map((draft) =>
        isDraftReady(draft) ? { ...draft, submitted: true } : draft,
      ),
    );

    setNotice({
      tone: "success",
      message:
        heldCount > 0
          ? `${eligible.length} entri ditandai tersimpan pada sesi ini. ${heldCount} baris ditahan karena belum lolos validasi atau keyakinan di bawah 75%.`
          : `${eligible.length} entri ditandai tersimpan pada sesi ini.`,
    });
  };

  const resetAll = () => {
    sessionRef.current += 1;

    if (singleDraft?.previewUrl) URL.revokeObjectURL(singleDraft.previewUrl);
    bulkDrafts.forEach((draft) => {
      if (draft.previewUrl) URL.revokeObjectURL(draft.previewUrl);
    });

    hashesRef.current.clear();
    pendingHashesRef.current.clear();
    setSingleDraft(null);
    setBulkDrafts([]);
    setSelectedBulkId(null);
    setNotice(null);
    setActiveTab("scan");
    setUploaderKey((key) => key + 1);
  };

  const handleClose = () => {
    resetAll();
    closeEntriPromoModal();
  };

  const tabs = [
    {
      id: "scan",
      label: "Scan AI",
      icon: <ScanLine className="h-3.5 w-3.5" />,
      content: (
        <ScanSinglePanel
          draft={singleDraft}
          uploaderKey={uploaderKey}
          notice={notice}
          onUpload={handleSingleUpload}
          onFileRemove={handleFileRemove}
          onDraftChange={handleSingleDraftChange}
          onReset={clearSingleDraft}
          onSubmit={handleSubmitSingle}
        />
      ),
    },
    {
      id: "bulk",
      label: "Scan AI Bulk",
      icon: <Files className="h-3.5 w-3.5" />,
      badge: bulkDrafts.length > 0 ? bulkDrafts.length : undefined,
      content: (
        <ScanBulkPanel
          drafts={bulkDrafts}
          selectedId={selectedBulkId}
          uploaderKey={uploaderKey}
          notice={notice}
          onUpload={handleBulkUpload}
          onFileRemove={handleFileRemove}
          onSelect={setSelectedBulkId}
          onDraftChange={handleBulkDraftChange}
          onSubmitAll={handleSubmitAll}
        />
      ),
    },
    {
      id: "manual",
      label: "Input Manual",
      icon: <PenLine className="h-3.5 w-3.5" />,
      content: <ManualEntryPanel />,
    },
  ];

  return (
    <SettleModal
      open={isOpen}
      onClose={handleClose}
      title="Entri Promo"
      description="Catat klaim promosi lewat scan AI, upload massal, atau input manual. Semua hasil masuk sebagai draf."
      size="2xl"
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
  );
}
