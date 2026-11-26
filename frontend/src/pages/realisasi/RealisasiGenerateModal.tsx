import { useState } from "react";
import { AlertCircle, CheckCircle2, ChevronRight, Layers, Loader2, Sparkles, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import {
  generateRealisasiPreview,
  executeGenerateRealisasi,
  type GenerateDryRunSummary,
} from "@/services/realisasi";
import { formatRupiah } from "@/lib/promo";
import { getApiErrorMessage } from "@/lib/errors";

interface RealisasiGenerateModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  defaultPeriode?: string;
}

export function RealisasiGenerateModal({
  isOpen,
  onClose,
  onSuccess,
  defaultPeriode,
}: RealisasiGenerateModalProps) {
  const [periodeMonth, setPeriodeMonth] = useState(
    defaultPeriode || new Date().toISOString().slice(0, 7)
  );
  const [isPreviewing, setIsPreviewing] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [previewData, setPreviewData] = useState<GenerateDryRunSummary | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const hasBudgetErrors = Boolean(
    previewData?.budget_errors && previewData.budget_errors.length > 0
  );

  if (!isOpen) return null;

  const handlePreview = async () => {
    if (!periodeMonth) {
      setErrorMsg("Pilih periode bulan terlebih dahulu.");
      return;
    }
    setErrorMsg(null);
    setSuccessMsg(null);
    setIsPreviewing(true);
    try {
      const data = await generateRealisasiPreview({ periode_month: periodeMonth });
      setPreviewData(data);
      if (data.total_kwitansi_tersedia === 0) {
        setErrorMsg("Tidak ditemukan kwitansi berstatus APPROVED untuk periode ini yang belum di-generate.");
      }
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Gagal memuat pratinjau rollup kwitansi."));
    } finally {
      setIsPreviewing(false);
    }
  };

  const handleExecute = async () => {
    if (!periodeMonth) return;
    setErrorMsg(null);
    setIsGenerating(true);
    try {
      const res = await executeGenerateRealisasi({ periode_month: periodeMonth });
      setSuccessMsg(res.message || "Rollup Realisasi berhasil di-generate!");
      setTimeout(() => {
        onSuccess();
        onClose();
      }, 1200);
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Gagal generate realisasi dari kwitansi."));
    } finally {
      setIsGenerating(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
      <div className="relative w-full max-w-2xl rounded-2xl border border-neutral-200 bg-white p-6 shadow-2xl dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex items-center justify-between border-b border-neutral-100 pb-4 dark:border-neutral-800">
          <div className="flex items-center gap-3">
            <div className="flex size-10 items-center justify-center rounded-xl bg-primary-50 text-primary-600 dark:bg-primary-950/50 dark:text-primary-400">
              <Layers className="size-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-neutral-900 dark:text-white">
                Generate Realisasi dari Kwitansi (Rollup)
              </h2>
              <p className="text-xs text-neutral-500 dark:text-neutral-400">
                Mengagregasikan kwitansi berstatus APPROVED menjadi satu draf realisasi per periode yang dapat mencakup beberapa program promo.
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-neutral-400 hover:bg-neutral-100 hover:text-neutral-700 dark:hover:bg-neutral-800 dark:hover:text-neutral-200"
          >
            <X className="size-5" />
          </button>
        </div>

        {errorMsg && (
          <div className="mt-4 flex items-center gap-2 rounded-xl bg-danger-50 p-3 text-xs text-danger-700 dark:bg-danger-950/30 dark:text-danger-300">
            <AlertCircle className="size-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {successMsg && (
          <div className="mt-4 flex items-center gap-2 rounded-xl bg-success-50 p-3 text-xs text-success-700 dark:bg-success-950/30 dark:text-success-300">
            <CheckCircle2 className="size-4 shrink-0" />
            <span>{successMsg}</span>
          </div>
        )}

        <div className="mt-4 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
              Periode Bulan (Format YYYY-MM)
            </label>
            <div className="flex gap-2">
              <Input
                type="month"
                value={periodeMonth}
                onChange={(e) => {
                  setPeriodeMonth(e.target.value);
                  setPreviewData(null);
                }}
                className="max-w-xs text-sm"
              />
              <Button
                type="button"
                variant="secondary"
                onClick={handlePreview}
                disabled={isPreviewing || isGenerating}
                className="flex items-center gap-2"
              >
                {isPreviewing ? (
                  <Loader2 className="size-4 animate-spin" />
                ) : (
                  <Sparkles className="size-4 text-primary-500" />
                )}
                <span>Pratinjau Dry-Run</span>
              </Button>
            </div>
          </div>

          {previewData && (
            <div className="rounded-xl border border-neutral-200 bg-neutral-50/70 p-4 dark:border-neutral-800 dark:bg-neutral-800/40">
              <div className="grid grid-cols-3 gap-3 text-center">
                <div className="rounded-lg bg-white p-2.5 shadow-xs dark:bg-neutral-900">
                  <div className="text-xs text-neutral-500">Program Tercakup</div>
                  <div className="text-lg font-bold text-neutral-900 dark:text-white">
                    {previewData.total_program_tercakup}
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2.5 shadow-xs dark:bg-neutral-900">
                  <div className="text-xs text-neutral-500">Kwitansi Siap Rollup</div>
                  <div className="text-lg font-bold text-neutral-900 dark:text-white">
                    {previewData.total_kwitansi_tersedia}
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2.5 shadow-xs dark:bg-neutral-900">
                  <div className="text-xs text-neutral-500">Total Nilai Realisasi</div>
                  <div className="text-lg font-bold text-primary-600 dark:text-primary-400">
                    {formatRupiah(previewData.total_nominal)}
                  </div>
                </div>
              </div>

              {(previewData.per_promo || previewData.programs || []).length > 0 && (
                <div className="mt-3 max-h-48 overflow-y-auto rounded-lg border border-neutral-200/60 bg-white dark:border-neutral-700/60 dark:bg-neutral-900">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-neutral-100 text-neutral-600 dark:bg-neutral-800 dark:text-neutral-300">
                      <tr>
                        <th className="p-2">Kode Promo</th>
                        <th className="p-2">Nama Promo</th>
                        <th className="p-2 text-center">Kwitansi</th>
                        <th className="p-2 text-right">Nominal</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-neutral-100 dark:divide-neutral-800">
                      {(previewData.per_promo || previewData.programs || []).map((p) => (
                        <tr key={p.promo_id}>
                          <td className="p-2 font-mono font-medium text-neutral-900 dark:text-white">
                            {p.kode_promo}
                          </td>
                          <td className="p-2 text-neutral-600 dark:text-neutral-400">
                            {p.nama_promo}
                          </td>
                          <td className="p-2 text-center text-neutral-700 dark:text-neutral-300">
                            {p.jumlah_kwitansi}
                          </td>
                          <td className="p-2 text-right font-medium text-neutral-900 dark:text-white">
                            {formatRupiah(p.total_nominal)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {hasBudgetErrors && (
                <div className="mt-3 rounded-lg border border-danger-200 bg-danger-50 p-3 text-xs text-danger-800 dark:border-danger-900/50 dark:bg-danger-950/30 dark:text-danger-300">
                  <div className="flex items-center gap-1.5 font-semibold text-danger-900 dark:text-danger-200">
                    <AlertCircle className="size-4 shrink-0 text-danger-600 dark:text-danger-400" />
                    <span>
                      Peringatan Budget ({previewData.budget_errors!.length} program melebihi sisa budget):
                    </span>
                  </div>
                  <ul className="mt-2 list-inside list-disc space-y-1">
                    {previewData.budget_errors!.map((err, idx) => (
                      <li key={idx}>
                        <span className="font-semibold">{err.kode_promo}</span>: {err.message}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="mt-6 flex justify-end gap-3 border-t border-neutral-100 pt-4 dark:border-neutral-800">
          <Button variant="outline" onClick={onClose} disabled={isGenerating}>
            Batal
          </Button>
          <Button
            variant="default"
            onClick={handleExecute}
            disabled={!previewData || previewData.total_kwitansi_tersedia === 0 || isGenerating || hasBudgetErrors}
            className="flex items-center gap-2"
          >
            {isGenerating ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <ChevronRight className="size-4" />
            )}
            <span>Proses Rollup Realisasi Sekarang</span>
          </Button>
        </div>
      </div>
    </div>
  );
}
