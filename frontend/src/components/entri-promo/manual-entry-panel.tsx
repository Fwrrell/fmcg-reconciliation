import { useEffect, useMemo, useRef, useState } from "react";
import { Cloud, FileCheck2, Paperclip, PenLine, Save } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Form } from "@/components/ui/form";
import {
  AnimatedFileUpload,
  type UploadFileItem,
} from "@/components/ui/animated-file-upload";
import {
  ACCEPTED_FILE_TYPES,
  MAX_FILE_SIZE,
  detectFileMime,
  formatFileSize,
  getMimeLabel,
  isValidPromoType,
  parseNumericInput,
  parseTaxRate,
} from "@/lib/promo";
import { NoticeBanner } from "./draft-badges";
import { PromoFields } from "./promo-fields";
import type {
  ManualAttachment,
  Notice,
  PromoFormValues,
} from "@/types/promo";

const STORAGE_KEY = "fmcg:entri-promo:manual-draft";

const emptyValues: PromoFormValues = {
  promoCode: "",
  criteria: "",
  promoType: "",
  grossAmount: "",
  useTax: false,
  taxRate: "11",
  notes: "",
};

function loadDraft(): PromoFormValues | null {
  if (typeof window === "undefined") return null;

  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;

    const parsed = JSON.parse(raw) as Partial<PromoFormValues>;

    return {
      promoCode:
        typeof parsed.promoCode === "string" ? parsed.promoCode : "",
      criteria: typeof parsed.criteria === "string" ? parsed.criteria : "",
      promoType:
        typeof parsed.promoType === "string" &&
        isValidPromoType(parsed.promoType)
          ? parsed.promoType
          : "",
      grossAmount:
        typeof parsed.grossAmount === "string" ? parsed.grossAmount : "",
      useTax: parsed.useTax === true,
      taxRate: typeof parsed.taxRate === "string" ? parsed.taxRate : "11",
      notes: typeof parsed.notes === "string" ? parsed.notes : "",
    };
  } catch {
    return null;
  }
}

export function ManualEntryPanel() {
  const [initialValues] = useState<PromoFormValues | null>(() => loadDraft());
  const [values, setValues] = useState<PromoFormValues>(
    initialValues ?? emptyValues,
  );
  const [attempted, setAttempted] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  const [attachment, setAttachment] = useState<ManualAttachment | null>(null);
  const [uploaderKey, setUploaderKey] = useState(0);
  const [notice, setNotice] = useState<Notice | null>(
    initialValues
      ? {
          tone: "info",
          message: "Draf sebelumnya dipulihkan dari perangkat ini.",
        }
      : null,
  );
  const valuesRef = useRef(values);
  const shouldPersistRef = useRef(true);

  useEffect(() => {
    valuesRef.current = values;
  }, [values]);

  useEffect(() => {
    if (submitted) return;

    const hasContent =
      values.promoCode.trim() ||
      values.criteria.trim() ||
      values.promoType ||
      values.grossAmount ||
      values.notes.trim();

    if (!hasContent) return;

    const timeout = window.setTimeout(() => {
      try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(values));
        setSavedAt(new Date());
      } catch {
        setSavedAt(null);
      }
    }, 600);

    return () => window.clearTimeout(timeout);
  }, [values, submitted]);

  useEffect(
    () => () => {
      if (!shouldPersistRef.current) return;

      const current = valuesRef.current;
      const hasContent =
        current.promoCode.trim() ||
        current.criteria.trim() ||
        current.promoType ||
        current.grossAmount ||
        current.notes.trim();

      if (!hasContent) return;

      try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(current));
      } catch {
        return;
      }
    },
    [],
  );

  useEffect(
    () => () => {
      if (attachment?.previewUrl) {
        URL.revokeObjectURL(attachment.previewUrl);
      }
    },
    [attachment?.previewUrl],
  );

  const errors = useMemo(() => {
    const next: Partial<
      Record<
        "promoCode" | "criteria" | "promoType" | "grossAmount" | "taxRate",
        string
      >
    > = {};

    if (!values.promoCode.trim()) {
      next.promoCode = "Kode promo wajib diisi.";
    }
    if (!values.criteria.trim()) {
      next.criteria = "Kriteria wajib diisi.";
    }
    if (!values.promoType) {
      next.promoType = "Pilih jenis promo.";
    }
    if (parseNumericInput(values.grossAmount) <= 0) {
      next.grossAmount = "Nominal harus lebih dari 0.";
    }
    if (values.useTax) {
      const rate = parseTaxRate(values.taxRate);
      if (rate <= 0 || rate > 100) {
        next.taxRate = "Tarif PPN harus antara 1 dan 100.";
      }
    }

    return next;
  }, [values]);

  const visibleErrors = attempted ? errors : {};
  const isValid = Object.keys(errors).length === 0;

  const handleChange = (patch: Partial<PromoFormValues>) => {
    setValues((current) => ({ ...current, ...patch }));
    setNotice(null);
  };

  const handleSaveDraft = () => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(values));
      setSavedAt(new Date());
      setNotice({
        tone: "success",
        message: "Draf disimpan di perangkat ini dan bisa dilanjutkan nanti.",
      });
    } catch {
      setNotice({
        tone: "warning",
        message: "Draf gagal disimpan di perangkat ini.",
      });
    }
  };

  const handleSubmit = () => {
    setAttempted(true);

    if (!isValid) {
      setNotice({
        tone: "warning",
        message: "Lengkapi field yang ditandai sebelum menyimpan entri.",
      });
      return;
    }

    setSubmitted(true);
    shouldPersistRef.current = false;
    setNotice({
      tone: "success",
      message:
        "Entri lolos validasi. Data siap dikirim ke server setelah integrasi API aktif.",
    });

    try {
      window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      setSavedAt(null);
    }
  };

  const handleReset = () => {
    shouldPersistRef.current = true;
    setValues(emptyValues);
    setAttempted(false);
    setSubmitted(false);
    setSavedAt(null);
    setNotice(null);
    setAttachment((current) => {
      if (current?.previewUrl) URL.revokeObjectURL(current.previewUrl);
      return null;
    });
    setUploaderKey((key) => key + 1);

    try {
      window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      setSavedAt(null);
    }
  };

  const handleAttachmentUpload = async (
    fileItem: UploadFileItem,
    onProgress: (progress: number) => void,
  ) => {
    const rawFile = fileItem.rawFile;
    if (!rawFile) throw new Error("File lampiran tidak tersedia.");

    if (rawFile.size > MAX_FILE_SIZE) {
      throw new Error(`Ukuran maksimal ${formatFileSize(MAX_FILE_SIZE)}.`);
    }

    const mimeType = await detectFileMime(rawFile);
    if (!mimeType) {
      throw new Error("Format lampiran harus PDF, JPG, JPEG, PNG, atau WebP.");
    }

    onProgress(80);

    setAttachment((current) => {
      if (current?.previewUrl) URL.revokeObjectURL(current.previewUrl);

      return {
        id: fileItem.id,
        name: rawFile.name,
        size: rawFile.size,
        mimeType,
        previewUrl: URL.createObjectURL(rawFile),
      };
    });

    onProgress(100);
  };

  const handleAttachmentRemove = (fileItem: UploadFileItem) => {
    setAttachment((current) => {
      if (!current || current.id !== fileItem.id) return current;
      if (current.previewUrl) URL.revokeObjectURL(current.previewUrl);
      return null;
    });
  };

  const savedTime = savedAt?.toLocaleTimeString("id-ID", {
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <div className="mx-auto max-w-3xl">
      <NoticeBanner notice={notice} />

      <div className="mb-4 flex items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-900 text-white">
          <PenLine className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <p className="text-sm font-semibold text-slate-900">
            Input Manual
          </p>
        </div>
      </div>

      <Form
        onSubmit={(event) => {
          event.preventDefault();
          handleSubmit();
        }}
      >
        <PromoFields
          values={values}
          errors={visibleErrors}
          onChange={handleChange}
          disabled={submitted}
          allowCreateCode
        />

        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                <Paperclip className="h-3.5 w-3.5 text-slate-400" />
                Lampiran (opsional)
              </p>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Unggah bukti fisik jika ada. Formulir tetap bisa disimpan tanpa
                lampiran.
              </p>
            </div>
            {attachment && (
              <span className="inline-flex shrink-0 items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] text-slate-600">
                <Paperclip className="h-2.5 w-2.5" />
                {getMimeLabel(attachment.mimeType)}
              </span>
            )}
          </div>

          <div className="mt-3">
            <AnimatedFileUpload
              key={uploaderKey}
              multiple={false}
              maxFiles={1}
              accept={ACCEPTED_FILE_TYPES}
              maxSize={MAX_FILE_SIZE}
              variant="compact"
              disabled={submitted}
              dropTitle="Unggah bukti dokumen"
              dropSubtitle="atau pilih satu file dari perangkat"
              uploadHandler={handleAttachmentUpload}
              onFileRemove={handleAttachmentRemove}
            />
          </div>

          {attachment?.previewUrl &&
            attachment.mimeType !== "application/pdf" && (
              <img
                src={attachment.previewUrl}
                alt={`Lampiran ${attachment.name}`}
                className="mt-3 h-32 w-full rounded-xl border border-slate-200 bg-slate-50 object-contain"
              />
            )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3">
          <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
            <Cloud className="h-3.5 w-3.5 text-slate-400" />
            {submitted
              ? "Entri selesai dan menunggu verifikasi."
              : savedAt
                ? `Draf tersimpan otomatis · ${savedTime}`
                : "Perubahan disimpan otomatis di device ini."}
          </div>

          <div className="flex items-center gap-2">
            {submitted ? (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={handleReset}
              >
                Entri Baru
              </Button>
            ) : (
              <>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  leftIcon={<Save className="h-3.5 w-3.5" />}
                  onClick={handleSaveDraft}
                >
                  Simpan Draf
                </Button>
                <Button
                  type="submit"
                  size="sm"
                  variant="primary"
                  leftIcon={<FileCheck2 className="h-3.5 w-3.5" />}
                >
                  Simpan Entri
                </Button>
              </>
            )}
          </div>
        </div>
      </Form>
    </div>
  );
}
