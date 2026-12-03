import { useState, useEffect } from "react";
import { X, Sparkles, CheckCircle2, AlertCircle, Link2, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import {
  getAlokasiSuggestions,
  allocateClaim,
} from "@/services/claim";
import type { AlokasiSuggestion } from "@/types/finance";
import { formatRupiah } from "@/lib/promo";
import { getApiErrorMessage } from "@/lib/errors";

interface ClaimAlokasiModalProps {
  claimId: string;
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  sisaClaim: number;
}

export function ClaimAlokasiModal({
  claimId,
  isOpen,
  onClose,
  onSuccess,
  sisaClaim,
}: ClaimAlokasiModalProps) {
  const [suggestions, setSuggestions] = useState<AlokasiSuggestion[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isAllocating, setIsAllocating] = useState<string | null>(null);
  const [nominalInputs, setNominalInputs] = useState<Record<string, number>>({});
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen && claimId) {
      loadSuggestions();
    }
  }, [isOpen, claimId]);

  const loadSuggestions = async () => {
    setIsLoading(true);
    setErrorMsg(null);
    try {
      const data = await getAlokasiSuggestions(claimId);
      setSuggestions(data);
      // Pre-fill inputs with remaining unallocated or sisaClaim
      const initial: Record<string, number> = {};
      data.forEach((s) => {
        initial[s.realisasi_baris_id] = Math.min(s.remaining_unallocated, sisaClaim);
      });
      setNominalInputs(initial);
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Gagal memuat saran alokasi realisasi."));
    } finally {
      setIsLoading(false);
    }
  };

  if (!isOpen) return null;

  const handleAllocate = async (suggestion: AlokasiSuggestion) => {
    const nominal = nominalInputs[suggestion.realisasi_baris_id] || 0;
    if (nominal <= 0) {
      setErrorMsg("Nominal alokasi harus lebih dari 0.");
      return;
    }
    if (nominal > sisaClaim) {
      setErrorMsg(
        `Nominal alokasi (${formatRupiah(nominal)}) melebihi sisa klaim yang tersedia (${formatRupiah(sisaClaim)}).`
      );
      return;
    }

    setErrorMsg(null);
    setIsAllocating(suggestion.realisasi_baris_id);
    try {
      await allocateClaim(claimId, {
        realisasi_baris_id: suggestion.realisasi_baris_id,
        nominal,
      });
      setSuccessMsg(`Berhasil mengalokasikan ${formatRupiah(nominal)} ke kwitansi ${suggestion.no_dokumen || ""}.`);
      setTimeout(() => {
        onSuccess();
        onClose();
      }, 900);
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Gagal menyimpan alokasi."));
    } finally {
      setIsAllocating(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
      <div className="relative max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-2xl border border-neutral-200 bg-white p-6 shadow-2xl dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex items-center justify-between border-b border-neutral-100 pb-4 dark:border-neutral-800">
          <div className="flex items-center gap-3">
            <div className="flex size-10 items-center justify-center rounded-xl bg-primary-50 text-primary-600 dark:bg-primary-950/50 dark:text-primary-400">
              <Sparkles className="size-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-neutral-900 dark:text-white">
                Saran Alokasi Realisasi Promo
              </h2>
              <p className="text-xs text-neutral-500">
                Pencocokan berbasis AI & Heuristik untuk menautkan klaim ke baris kwitansi realisasi resmi.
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

        {/* Sisa Klaim Banner */}
        <div className="mt-4 flex items-center justify-between rounded-xl bg-neutral-50 p-3 text-xs dark:bg-neutral-800">
          <span className="text-neutral-600 dark:text-neutral-300">
            Sisa Klaim yang Belum Dialokasikan:
          </span>
          <span className="font-mono text-base font-bold text-primary-600 dark:text-primary-400">
            {formatRupiah(sisaClaim)}
          </span>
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

        {/* Suggestion List */}
        <div className="mt-4 space-y-3">
          {isLoading ? (
            <div className="flex h-40 items-center justify-center">
              <Loader2 className="size-6 animate-spin text-primary-500" />
            </div>
          ) : suggestions.length === 0 ? (
            <div className="rounded-xl border border-dashed border-neutral-200 p-8 text-center text-xs text-neutral-500 dark:border-neutral-700">
              Tidak ada kandidat baris realisasi yang cocok untuk program ini saat ini.
            </div>
          ) : (
            suggestions.map((item) => {
              const currentInput = nominalInputs[item.realisasi_baris_id] || 0;
              const isMatchHigh = item.confidence_score >= 0.7;

              return (
                <div
                  key={item.realisasi_baris_id}
                  className="rounded-xl border border-neutral-200 bg-white p-4 transition-all hover:border-primary-300 dark:border-neutral-800 dark:bg-neutral-900"
                >
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold text-neutral-900 dark:text-white">
                          {item.no_dokumen || "Kwitansi"}
                        </span>
                        <span
                          className={`rounded-md px-2 py-0.5 text-[10px] font-bold ${
                            isMatchHigh
                              ? "bg-success-100 text-success-700 dark:bg-success-950/50 dark:text-success-300"
                              : "bg-primary-100 text-primary-700 dark:bg-primary-950/50 dark:text-primary-300"
                          }`}
                        >
                          Kecocokan {Math.round(item.confidence_score * 100)}%
                        </span>
                      </div>
                      <div className="mt-1 text-xs text-neutral-600 dark:text-neutral-400">
                        {item.outlet_name || "Tanpa Nama Outlet"} • {item.kode_promo}
                      </div>
                      {item.match_reasons.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1">
                          {item.match_reasons.map((reason, rIdx) => (
                            <span
                              key={rIdx}
                              className="rounded-md bg-neutral-100 px-2 py-0.5 text-[10px] text-neutral-600 dark:bg-neutral-800 dark:text-neutral-300"
                            >
                              ✓ {reason}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="flex flex-col items-end gap-2">
                      <div className="text-right">
                        <div className="text-[11px] text-neutral-500">Nilai Realisasi</div>
                        <div className="font-mono text-xs font-bold text-neutral-900 dark:text-white">
                          {formatRupiah(item.nilai_realisasi)}
                        </div>
                        <div className="text-[10px] text-neutral-500">
                          Sisa bebas: {formatRupiah(item.remaining_unallocated)}
                        </div>
                      </div>

                      <div className="flex items-center gap-2">
                        <Input
                          type="number"
                          min="0"
                          max={Math.min(item.remaining_unallocated, sisaClaim)}
                          value={currentInput || ""}
                          onChange={(e) =>
                            setNominalInputs({
                              ...nominalInputs,
                              [item.realisasi_baris_id]: parseFloat(e.target.value) || 0,
                            })
                          }
                          className="h-8 w-36 text-xs font-mono"
                          placeholder="Nominal"
                        />
                        <Button
                          size="sm"
                          onClick={() => handleAllocate(item)}
                          disabled={
                            isAllocating !== null ||
                            currentInput <= 0 ||
                            currentInput > sisaClaim ||
                            currentInput > item.remaining_unallocated + 0.01
                          }
                          className="h-8 gap-1 px-3 text-xs whitespace-nowrap"
                        >
                          {isAllocating === item.realisasi_baris_id ? (
                            <Loader2 className="size-3.5 animate-spin" />
                          ) : (
                            <Link2 className="size-3.5" />
                          )}
                          <span>Alokasikan</span>
                        </Button>
                      </div>
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>

        <div className="mt-6 flex justify-end border-t border-neutral-100 pt-4 dark:border-neutral-800">
          <Button variant="outline" onClick={onClose}>
            Tutup
          </Button>
        </div>
      </div>
    </div>
  );
}
