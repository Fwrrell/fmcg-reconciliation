import { useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  Archive,
  ArrowRight,
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  Loader2,
  UploadCloud,
} from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { useAuthStore } from "@/store/useAuthStore";
import {
  listImportBatches,
  uploadImportFile,
  type ImportBatchRow,
} from "@/services/promo";

const IMPORT_PROFILES = [
  {
    id: "FCID_MONITORING",
    name: "Monitoring FCID (Excel)",
    kategori: "ON INVOICE",
    ext: ".xlsx",
    icon: FileSpreadsheet,
    targetLabel: "Master Promo",
    description:
      "Rekap program ON INVOICE FCID untuk pendaftaran otomatis Master Promo & alokasi Budget.",
    accept:
      ".xlsx,.xls,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    disabled: false,
  },
  {
    id: "VERMIS_GT",
    name: "Vermis GT Kino (ZIP)",
    kategori: "CASH",
    ext: ".zip",
    icon: Archive,
    targetLabel: "Master Promo & Entri Promo",
    description:
      "Arsip ZIP berisi rekap Excel klaim promosi (EXL*.xlsx). (Tahap pengembangan / Segera hadir)",
    accept: ".zip,application/zip,application/x-zip-compressed",
    disabled: true,
  },
  {
    id: "RETUR_DIGITAL",
    name: "Nota Retur / Removal (PDF)",
    kategori: "RETUR / REMOVAL",
    ext: ".pdf",
    icon: FileText,
    targetLabel: "Master Promo & Entri Promo",
    description:
      "File PDF Nota Retur digital atau bukti sewa rak/display. (Tahap pengembangan / Segera hadir)",
    accept: ".pdf,application/pdf",
    disabled: true,
  },
];

export default function ImportUploadPage() {
  const navigate = useNavigate();
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";

  const [selectedProfile, setSelectedProfile] = useState("FCID_MONITORING");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const activeProfile =
    IMPORT_PROFILES.find((p) => p.id === selectedProfile) ?? IMPORT_PROFILES[0];

  const {
    data: batches = [],
    isLoading: loadingBatches,
    refetch: refetchBatches,
  } = useQuery<ImportBatchRow[]>({
    queryKey: ["import-batches", divisionId],
    enabled: Boolean(divisionId),
    queryFn: () => listImportBatches(divisionId),
  });

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setSelectedFile(e.target.files[0]);
      setUploadError(null);
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      const file = e.dataTransfer.files[0];
      setSelectedFile(file);
      setUploadError(null);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      setUploadError("Silakan pilih file terlebih dahulu.");
      return;
    }
    if (!divisionId) {
      setUploadError("Pilih divisi aktif terlebih dahulu.");
      return;
    }

    setUploading(true);
    setUploadError(null);

    try {
      const res = await uploadImportFile(
        selectedFile,
        selectedProfile,
        divisionId,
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
        title="Impor Dokumen Promo & Klaim"
        description="Unggah file batch rekonsiliasi dari principal (Vermis GT, Monitoring FCID, Nota Retur) ke staging area untuk verifikasi sebelum diposting."
      />

      {/* Upload Box Card */}
      <div className="rounded-2xl border border-line bg-panel p-6 shadow-xs">
        <h3 className="text-base font-semibold text-ink-12">
          Pilih Format & Unggah File
        </h3>
        <p className="mt-1 text-xs text-ink-10">
          Pilih profil berkas yang sesuai dengan format dokumen yang akan diimpor.
        </p>

        {/* Profile Selector Cards */}
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          {IMPORT_PROFILES.map((prof) => {
            const Icon = prof.icon;
            const isSelected = selectedProfile === prof.id;
            const isDisabled = Boolean(prof.disabled);
            return (
              <div
                key={prof.id}
                onClick={() => {
                  if (isDisabled) return;
                  setSelectedProfile(prof.id);
                  setSelectedFile(null);
                  setUploadError(null);
                }}
                className={`relative flex flex-col justify-between rounded-xl border p-4 transition-all ${
                  isDisabled
                    ? "cursor-not-allowed opacity-50 border-line bg-ink-2/10"
                    : isSelected
                    ? "cursor-pointer border-primary bg-primary/5 shadow-xs"
                    : "cursor-pointer border-line bg-ink-2/30 hover:border-line-hover hover:bg-ink-2/60"
                }`}
              >
                <div>
                  <div className="flex items-center justify-between">
                    <span
                      className={`inline-flex rounded-md p-2 ${
                        isSelected
                          ? "bg-primary text-primary-foreground"
                          : "bg-ink-3 text-ink-11"
                      }`}
                    >
                      <Icon className="size-5" />
                    </span>
                    <span className="rounded bg-ink-3 px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-ink-11">
                      {prof.kategori}
                    </span>
                  </div>
                  <h4 className="mt-3 text-sm font-semibold text-ink-12">
                    {prof.name}
                  </h4>
                  <p className="mt-1 text-xs text-ink-10 leading-relaxed">
                    {prof.description}
                  </p>
                </div>
                <div className="mt-3 flex items-center justify-between border-t border-line/60 pt-2 text-[11px] font-medium text-ink-9">
                  <span>Ekstensi: {prof.ext}</span>
                  <span className="rounded bg-primary/10 px-1.5 py-0.5 text-[10px] font-medium text-primary">
                    Tujuan: {prof.targetLabel}
                  </span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Dropzone */}
        <div
          onDragOver={(e) => e.preventDefault()}
          onDrop={handleDrop}
          className="mt-6 flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-line bg-ink-2/20 p-8 text-center transition-colors hover:border-primary/50"
        >
          <UploadCloud className="size-10 text-ink-8" />
          <p className="mt-2 text-sm font-medium text-ink-12">
            Tarik & jatuhkan file {activeProfile.ext} di sini, atau klik untuk memilih
          </p>
          <p className="mt-1 text-xs text-ink-9">
            Mendukung format {activeProfile.name} (maksimal 50 MB)
          </p>

          <input
            ref={fileInputRef}
            type="file"
            accept={activeProfile.accept}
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
            Pilih Berkas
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
            disabled={!selectedFile || uploading}
            onClick={handleUpload}
            className="min-w-[140px]"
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
                  const validCount = (b as any).valid_rows ?? (b.summary as any)?.valid ?? 0;
                  const errorCount = (b as any).error_rows ?? (b.summary as any)?.error ?? 0;
                  return (
                    <tr key={b.id} className="hover:bg-ink-2/30">
                      <td className="px-4 py-3 font-mono text-ink-11">
                        {new Date(b.created_at).toLocaleString("id-ID")}
                      </td>
                      <td className="px-4 py-3 font-medium text-ink-12">
                        {b.file_type || (b as any).source_profile}
                      </td>
                      <td className="px-4 py-3 font-mono text-ink-10 truncate max-w-[200px]" title={b.filename}>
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
                        <span
                          className={`inline-flex rounded px-2 py-0.5 text-[11px] font-semibold ${
                            b.status === "POSTED"
                            ? "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]"
                            : b.status === "STAGED"
                            ? "bg-amber-500/10 text-amber-500"
                            : b.status === "CANCELLED"
                            ? "bg-ink-3 text-ink-10"
                            : "bg-[var(--status-rejected-tint)] text-[var(--status-rejected-text)]"
                        }`}
                      >
                        {b.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => navigate(`/import/${b.id}`)}
                        className="h-7 text-xs text-primary hover:text-primary font-medium"
                      >
                        {b.status === "STAGED" ? "Tinjau & Posting" : "Detail"}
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
