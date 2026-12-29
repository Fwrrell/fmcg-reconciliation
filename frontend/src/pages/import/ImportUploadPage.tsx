import { useState, useRef } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FileSpreadsheet,
  Loader2,
  UploadCloud,
} from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { PROMO_TYPE_OPTIONS } from "@/lib/promo";
import { useAuthStore } from "@/store/useAuthStore";
import {
  listImportBatches,
  uploadExcelImport,
  type ImportBatchRow,
} from "@/services/promo";

const PROFILE_LABELS: Record<string, string> = {
  KWITANSI_BP: "Import Kwitansi (No. BP)",
  FCID_MONITORING: "Monitoring FCID (Master Promo)",
  PROMO_FCID: "Monitoring FCID (Master Promo)",
  PEMBAYARAN_DCV: "Pembayaran Klaim DCV (CN / Transfer)",
  CN_BR4: "Mutasi GL BR4 (Arsip)",
};

type ImportProfile = "KWITANSI_BP" | "FCID_MONITORING" | "PEMBAYARAN_DCV";

function normalizeProfileParam(raw: string | null): ImportProfile {
  const upper = (raw ?? "").trim().toUpperCase();
  if (upper === "FCID_MONITORING" || upper === "PROMO_FCID") {
    return "FCID_MONITORING";
  }
  if (
    upper === "PEMBAYARAN_DCV" ||
    upper === "DCV_PAYMENT" ||
    upper === "ND_PEMBAYARAN_DCV"
  ) {
    return "PEMBAYARAN_DCV";
  }
  return "KWITANSI_BP";
}

function normalizeJenisParam(raw: string | null): "" | "CN" | "TF" {
  const upper = (raw ?? "").trim().toUpperCase();
  if (upper === "CN" || upper === "TF") return upper;
  return "";
}

export default function ImportUploadPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";

  const initialProfile = normalizeProfileParam(searchParams.get("file_type"));
  const initialJenis = normalizeJenisParam(searchParams.get("jenis"));
  const [fileProfile, setFileProfile] = useState<ImportProfile>(initialProfile);
  const [category, setCategory] = useState(
    initialProfile === "FCID_MONITORING" ? "ON_INVOICE" : "",
  );
  const [jenisPembayaran, setJenisPembayaran] = useState(initialJenis);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const {
    data: batches = [],
    isLoading: loadingBatches,
    refetch: refetchBatches,
  } = useQuery<ImportBatchRow[]>({
    queryKey: ["import-batches", divisionId],
    enabled: Boolean(divisionId),
    queryFn: () => listImportBatches(divisionId),
  });

  const validateAndSetFile = (file: File) => {
    if (!file.name.match(/\.(xlsx|xls)$/i)) {
      setUploadError("Hanya file Excel (.xlsx atau .xls) yang diperbolehkan.");
      return;
    }
    setSelectedFile(file);
    setUploadError(null);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      validateAndSetFile(e.target.files[0]);
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      validateAndSetFile(e.dataTransfer.files[0]);
    }
  };

  const handleUpload = async () => {
    if (fileProfile === "FCID_MONITORING" && !category) {
      setUploadError("Silakan pilih kategori promo terlebih dahulu.");
      return;
    }
    if (!selectedFile) {
      setUploadError("Silakan pilih file terlebih dahulu.");
      return;
    }
    if (!divisionId) {
      setUploadError("Pilih divisi aktif terlebih dahulu.");
      return;
    }
    if (fileProfile === "PEMBAYARAN_DCV" && jenisPembayaran !== "CN" && jenisPembayaran !== "TF") {
      setUploadError("Jenis pembayaran (CN atau Transfer) wajib dipilih.")
    }

    setUploading(true);
    setUploadError(null);

    try {
      const res = await uploadExcelImport(
        selectedFile,
        divisionId,
        fileProfile === "PEMBAYARAN_DCV" ? undefined : category || undefined,
        fileProfile,
        fileProfile === "PEMBAYARAN_DCV"
          ? jenisPembayaran || undefined
          : undefined,
      );
      void refetchBatches();
      navigate(`/import/${res.batch_id}`);
    } catch (err: any) {
      const msg =
        err?.response?.data?.message ||
        err?.response?.data?.error?.message ||
        err?.message ||
        "Gagal mengunggah dan memproses file impor.";
      setUploadError(msg);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-8">
      <PageHeader
        title="Import Dokumen Excel"
        description="Upload file Excel dari principal untuk direview terlebih dahulu sebelum diposting ke sistem."
      />

      {/* Upload Box Card */}
      <div className="rounded-2xl border border-line bg-panel p-6 shadow-xs">
        <h3 className="text-base font-semibold text-ink-12">
          Upload File Excel
        </h3>
        <p className="mt-1 text-xs text-ink-10">
          Pilih jenis dokumen dan upload file Excel (.xlsx / .xls) untuk
          direview sebelum diposting.
        </p>

        {/* Profile & Category Select */}
        <div className="mt-4 grid max-w-2xl gap-4 sm:grid-cols-2">
          <div className="space-y-1.5">
            <label
              htmlFor="import-profile-select"
              className="block text-xs font-medium text-ink-11"
            >
              Profil Dokumen <span className="text-red-500">*</span>
            </label>
            <select
              id="import-profile-select"
              value={fileProfile}
              onChange={(e) => {
                const nextProfile = normalizeProfileParam(e.target.value);
                setFileProfile(nextProfile);
                if (nextProfile === "FCID_MONITORING") {
                  setCategory((prev) =>
                    prev === "ON_INVOICE" || prev === "CASH" ? prev : "ON_INVOICE",
                  );
                } else {
                  setCategory("");
                }
                setUploadError(null);
              }}
              className="w-full rounded-lg border border-line bg-panel px-3 py-2 text-xs text-ink-12 transition-colors focus:border-primary focus:outline-none"
            >
              <option value="KWITANSI_BP">
                Import Kwitansi (No. BP / No. Kwitansi)
              </option>
              <option value="FCID_MONITORING">
                Monitoring FCID (Master Promo)
              </option>
              <option value="PEMBAYARAN_DCV">
                Pembayaran Klaim (CN / Transfer)
              </option>
            </select>
          </div>

          {fileProfile === "PEMBAYARAN_DCV" ? (
            <div className="space-y-1.5">
              <label
                htmlFor="import-jenis-pembayaran-select"
                className="block text-xs font-medium text-ink-11"
              >
                Jenis Pembayaran <span className="text-red-500">*</span>
              </label>
              <select
                id="import-jenis-pembayaran-select"
                value={jenisPembayaran}
                onChange={(e) => {
                  setJenisPembayaran(normalizeJenisParam(e.target.value));
                  setUploadError(null);
                }}
                className="w-full rounded-lg border border-line bg-panel px-3 py-2 text-xs text-ink-12 transition-colors focus:border-primary focus:outline-none"
              >
                <option value="" disabled>Pilih jenis pembayaran...</option>
                <option value="TF">Transfer</option>
                <option value="CN">Credit Note</option>
              </select>
            </div>
          ) : (
            <div className="space-y-1.5">
              <label
                htmlFor="import-category-select"
                className="block text-xs font-medium text-ink-11"
              >
                Kategori Promo{" "}
                {fileProfile === "FCID_MONITORING" ? (
                  <span className="text-red-500">*</span>
                ) : (
                  <span className="text-ink-9">(Opsional / Default)</span>
                )}
              </label>
              <select
                id="import-category-select"
                value={category}
                onChange={(e) => {
                  setCategory(e.target.value);
                  setUploadError(null);
                }}
                className="w-full rounded-lg border border-line bg-panel px-3 py-2 text-xs text-ink-12 transition-colors focus:border-primary focus:outline-none"
              >
                {fileProfile !== "FCID_MONITORING" && (
                  <option value="">
                    Sesuai kolom TYPE di Excel (default Off Invoice)
                  </option>
                )}
                {PROMO_TYPE_OPTIONS.filter(
                  (opt) =>
                    fileProfile !== "FCID_MONITORING" ||
                    opt.value === "ON_INVOICE" ||
                    opt.value === "CASH",
                ).map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              {fileProfile === "FCID_MONITORING" && (
                <p className="text-[11px] text-ink-9">
                  {category === "ON_INVOICE"
                    ? "Budget diambil dari kolom promo_claim_amount (nilai DPP / non-PPN)."
                    : category === "CASH"
                      ? "Budget diambil dari kolom promo_claim_balance (nilai DPP / non-PPN)."
                      : "Pilih On Invoice (kolom promo_claim_amount) atau Cash (kolom promo_claim_balance); nilai diimpor sebagai DPP / non-PPN."}
                </p>
              )}
              {fileProfile === "KWITANSI_BP" && (
                <p className="text-[11px] text-ink-9">
                  No. BP otomatis dipakai sebagai Kode Master Promo (dibuat otomatis jika belum ada).
                </p>
              )}
            </div>
          )}
        </div>

        {/* Dropzone */}
        <div
          onDragOver={(e) => e.preventDefault()}
          onDrop={handleDrop}
          className="mt-5 flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-line bg-ink-2/20 p-8 text-center transition-colors hover:border-primary/50"
        >
          <FileSpreadsheet className="size-10 text-ink-8" />
          <p className="mt-2 text-sm font-medium text-ink-12">
            Drop file Excel (.xlsx / .xls) di sini, atau klik untuk memilih
          </p>
          <p className="mt-1 text-xs text-ink-9">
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
            className="mt-4"
            onClick={() => fileInputRef.current?.click()}
          >
            <UploadCloud className="mr-1.5 size-4" />
            Pilih File
          </Button>

          {selectedFile && (
            <div className="mt-4 flex items-center gap-2 rounded-lg border border-primary/30 bg-primary/10 px-4 py-2 text-xs font-medium text-primary">
              <CheckCircle2 className="size-4 shrink-0" />
              <span>
                {selectedFile.name} ({(selectedFile.size / 1024).toFixed(1)} KB)
              </span>
            </div>
          )}
        </div>

        {uploadError && (
          <div className="mt-4 flex items-center gap-2 rounded-lg border border-[var(--status-rejected-border)] bg-[var(--status-rejected-tint)] p-3 text-xs text-[var(--status-rejected-text)]">
            <AlertCircle className="size-4 shrink-0" />
            <span>{uploadError}</span>
          </div>
        )}

        {/* Action Button */}
        <div className="mt-6 flex items-center justify-end">
          <Button
            type="button"
            variant="default"
            disabled={
              !selectedFile ||
              (fileProfile === "FCID_MONITORING" && !category) ||
              uploading
            }
            onClick={handleUpload}
            className="min-w-[140px] whitespace-nowrap"
          >
            {uploading ? (
              <>
                <Loader2 className="mr-1.5 size-4 animate-spin" />
                Memproses Berkas...
              </>
            ) : (
              <>
                Mulai Impor & Tinjau
                <ArrowRight className="ml-1.5 size-4" />
              </>
            )}
          </Button>
        </div>
      </div>

      {/* Import History Table */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold uppercase tracking-wider text-ink-10">
          Riwayat Batch Dokumen
        </h3>

        {loadingBatches ? (
          <div className="flex h-32 items-center justify-center rounded-xl border border-line bg-panel">
            <Loader2 className="size-6 animate-spin text-ink-8" />
          </div>
        ) : batches.length === 0 ? (
          <div className="rounded-xl border border-line bg-panel p-8 text-center text-sm text-ink-10">
            Belum ada riwayat batch impor pada divisi ini.
          </div>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-line bg-panel shadow-xs">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line bg-ink-2/60 text-ink-10 font-semibold uppercase">
                <tr>
                  <th className="px-4 py-3">Waktu Impor</th>
                  <th className="px-4 py-3">Profil Dokumen</th>
                  <th className="px-4 py-3">Nama File</th>
                  <th className="px-4 py-3 text-right">Total Baris</th>
                  <th className="px-4 py-3 text-right">Valid</th>
                  <th className="px-4 py-3 text-right">Error</th>
                  <th className="px-4 py-3 text-center">Status</th>
                  <th className="px-4 py-3 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {batches.map((b) => {
                  const validCount =
                    (b as any).valid_rows ?? (b.summary as any)?.valid ?? 0;
                  const errorCount =
                    (b as any).error_rows ?? (b.summary as any)?.error ?? 0;
                  const isFcidFile =
                    b.file_type === "PROMO_FCID" ||
                    b.file_type === "PROMO_BP" ||
                    b.file_type === "FCID_MONITORING";
                  return (
                    <tr key={b.id} className="hover:bg-ink-2/30">
                      <td className="px-4 py-3 font-mono text-ink-11">
                        {new Date(b.created_at).toLocaleString("id-ID")}
                      </td>
                      <td className="px-4 py-3 font-medium text-ink-12">
                        {PROFILE_LABELS[b.file_type] ||
                          b.file_type ||
                          (b as any).source_profile}
                      </td>
                      <td
                        className="px-4 py-3 font-mono text-ink-10 truncate max-w-[200px]"
                        title={b.filename}
                      >
                        {b.filename}
                      </td>
                      <td className="px-4 py-3 text-right tabular text-ink-12 font-medium">
                        {b.total_rows}
                      </td>
                      <td className="px-4 py-3 text-right tabular text-[var(--status-approved-text)] font-medium">
                        {validCount}
                      </td>
                      <td className="px-4 py-3 text-right tabular text-[var(--status-rejected-text)] font-medium">
                        {errorCount}
                      </td>
                      <td className="px-4 py-3 text-center">
                        <StatusBadge status={b.status} />
                      </td>
                      <td className="px-4 py-3 text-right">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => navigate(`/import/${b.id}`)}
                          className="h-7 text-xs text-primary hover:text-primary font-medium"
                        >
                          {b.status === "STAGED"
                            ? isFcidFile
                              ? "Tinjau & Ajukan"
                              : "Tinjau & Posting"
                            : b.status === "PENDING_APPROVAL"
                              ? "Tinjau Approval"
                              : "Detail"}
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
