import { useState, useRef, type ChangeEvent, type DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FileSpreadsheet,
  Loader2,
  UploadCloud,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { PROMO_TYPE_OPTIONS } from "@/lib/promo";
import { getApiErrorMessage, uploadExcelImport } from "@/services/promo";

interface ExcelImportPanelProps {
  divisionId: string;
  onClose?: () => void;
}

export function ExcelImportPanel({ divisionId, onClose }: ExcelImportPanelProps) {
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [fileProfile, setFileProfile] = useState<
    "KWITANSI_BP" | "FCID_MONITORING"
  >("KWITANSI_BP");
  const [category, setCategory] = useState<string>("");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);

  const validateAndSetFile = (candidate: File) => {
    if (!candidate.name.match(/\.(xlsx|xls)$/i)) {
      setError("Hanya berkas Excel (.xlsx atau .xls) yang diperbolehkan.");
      return;
    }
    setFile(candidate);
    setError(null);
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      validateAndSetFile(e.target.files[0]);
    }
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      validateAndSetFile(e.dataTransfer.files[0]);
    }
  };

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(true);
  };

  const handleDragLeave = () => {
    setIsDragOver(false);
  };

  const handleSubmit = async () => {
    if (fileProfile === "FCID_MONITORING" && !category) {
      setError("Pilih kategori promo terlebih dahulu.");
      return;
    }
    if (!file) {
      setError("Silakan pilih berkas Excel terlebih dahulu.");
      return;
    }
    if (!divisionId) {
      setError("Pilih divisi aktif terlebih dahulu.");
      return;
    }

    setUploading(true);
    setError(null);

    try {
      const res = await uploadExcelImport(
        file,
        divisionId,
        category || undefined,
        fileProfile,
      );
      if (onClose) {
        onClose();
      }
      navigate(`/import/${res.batch_id}`);
    } catch (err: unknown) {
      setError(getApiErrorMessage(err, "Gagal mengunggah berkas Excel."));
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Profile & Category selector */}
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1.5">
          <label
            htmlFor="excel-profile-select"
            className="block text-xs font-medium text-ink-11"
          >
            Profil Dokumen <span className="text-red-500">*</span>
          </label>
          <select
            id="excel-profile-select"
            value={fileProfile}
            onChange={(e) => {
              setFileProfile(
                e.target.value as "KWITANSI_BP" | "FCID_MONITORING",
              );
              setError(null);
            }}
            className="w-full rounded-lg border border-line bg-panel px-3 py-2 text-xs text-ink-12 transition-colors focus:border-primary focus:outline-none"
          >
            <option value="KWITANSI_BP">
              Import Kwitansi (No. BP / No. Kwitansi)
            </option>
            <option value="FCID_MONITORING">
              Monitoring FCID (Master Promo)
            </option>
          </select>
        </div>

        <div className="space-y-1.5">
          <label
            htmlFor="excel-category-select"
            className="block text-xs font-medium text-ink-11"
          >
            Kategori Promo{" "}
            {fileProfile === "FCID_MONITORING" ? (
              <span className="text-red-500">*</span>
            ) : (
              <span className="text-ink-9">(Opsional)</span>
            )}
          </label>
          <select
            id="excel-category-select"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setError(null);
            }}
            className="w-full rounded-lg border border-line bg-panel px-3 py-2 text-xs text-ink-12 transition-colors focus:border-primary focus:outline-none"
          >
            <option value="">
              {fileProfile === "KWITANSI_BP"
                ? "Sesuai kolom TYPE di Excel"
                : "Pilih kategori promo"}
            </option>
            {PROMO_TYPE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
          {fileProfile === "FCID_MONITORING" && (
            <p className="text-[11px] text-ink-9">
              {category === "ON_INVOICE"
                ? "Kolom budget: promo_claim_amount (DPP / non-PPN)."
                : category === "CASH"
                  ? "Kolom budget: promo_claim_balance (DPP / non-PPN)."
                  : "On Invoice -> promo_claim_amount, Cash -> promo_claim_balance (DPP / non-PPN)."}
            </p>
          )}
        </div>
      </div>

      {/* File dropzone */}
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition-colors ${
          isDragOver
            ? "border-primary bg-primary/5"
            : "border-line bg-ink-2/20 hover:border-primary/50"
        }`}
      >
        <FileSpreadsheet className="size-9 text-ink-8" />
        <p className="mt-2 text-xs font-medium text-ink-12">
          Tarik & jatuhkan file Excel (.xlsx / .xls) ke sini, atau klik tombol di bawah
        </p>
        <p className="mt-1 text-[11px] text-ink-9">
          Hanya format .xlsx atau .xls (maksimal 50 MB)
        </p>

        <input
          ref={fileInputRef}
          type="file"
          accept=".xlsx,.xls,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel"
          onChange={handleFileChange}
          className="hidden"
        />

        <Button
          type="button"
          variant="outline"
          size="sm"
          className="mt-3 text-xs"
          onClick={() => fileInputRef.current?.click()}
        >
          <UploadCloud className="mr-1.5 size-3.5" />
          Pilih Berkas Excel
        </Button>

        {file && (
          <div className="mt-3 flex items-center gap-2 rounded-lg border border-primary/30 bg-primary/10 px-3 py-1.5 text-xs text-primary">
            <CheckCircle2 className="size-4 shrink-0" />
            <span className="font-mono truncate max-w-xs">{file.name}</span>
            <span className="text-[11px] text-ink-10">
              ({(file.size / 1024).toFixed(1)} KB)
            </span>
            <button
              type="button"
              onClick={() => setFile(null)}
              className="ml-1 text-ink-9 hover:text-ink-12"
              title="Hapus file"
            >
              <X className="size-3.5" />
            </button>
          </div>
        )}
      </div>

      {/* Info note */}
      <p className="text-[11px] text-ink-10 leading-relaxed">
        Catatan: Hanya berkas Excel yang diterima. Pemetaan baris dan verifikasi data akan dilakukan pada halaman tinjau impor berikutnya.
      </p>

      {/* Error banner */}
      {error && (
        <div className="flex items-center gap-2 rounded-lg border border-[var(--status-rejected-border)] bg-[var(--status-rejected-tint)] p-2.5 text-xs text-[var(--status-rejected-text)]">
          <AlertCircle className="size-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Submit button */}
      <div className="flex items-center justify-end pt-2">
        <Button
          type="button"
          variant="default"
          size="sm"
          disabled={
            !file ||
            (fileProfile === "FCID_MONITORING" && !category) ||
            uploading
          }
          onClick={handleSubmit}
          className="min-w-[130px] whitespace-nowrap"
        >
          {uploading ? (
            <>
              <Loader2 className="mr-1.5 size-3.5 animate-spin" />
              Mengunggah...
            </>
          ) : (
            <>
              Impor & Tinjau
              <ArrowRight className="ml-1.5 size-3.5" />
            </>
          )}
        </Button>
      </div>
    </div>
  );
}
