import { useMemo, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronRight,
  Layers,
  Loader2,
  Search,
  Sparkles,
  X,
} from "lucide-react";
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

interface EntrySelection {
  checked: boolean;
  nominal: string;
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
  const [selections, setSelections] = useState<Record<string, EntrySelection>>({});
  const [entrySearch, setEntrySearch] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const entries = previewData?.entries ?? [];

  const filteredEntries = useMemo(() => {
    const q = entrySearch.trim().toLowerCase();
    if (!q) return entries;
    return entries.filter((e) => {
      const text = `${e.kode_promo ?? ""} ${e.nama_promo ?? ""} ${e.outlet_name ?? ""} ${e.no_dokumen ?? ""}`.toLowerCase();
      return text.includes(q);
    });
  }, [entries, entrySearch]);

  const selectedEntries = useMemo(() => {
    return entries
      .filter((e) => selections[e.entri_id]?.checked)
      .map((e) => {
        const rawNom = Number(selections[e.entri_id]?.nominal ?? e.remaining_nominal);
        return {
          ...e,
          chosenNominal: Number.isFinite(rawNom) ? rawNom : 0,
        };
      });
  }, [entries, selections]);

  const selectedStats = useMemo(() => {
    if (entries.length === 0 && previewData) {
      return {
        programCount: previewData.total_program_tercakup,
        kwitansiCount: previewData.total_kwitansi_tersedia,
        totalNominal: previewData.total_nominal,
      };
    }
    const promoSet = new Set(selectedEntries.map((e) => e.promo_id));
    const sum = selectedEntries.reduce((acc, e) => acc + Math.max(0, e.chosenNominal), 0);
    return {
      programCount: promoSet.size,
      kwitansiCount: selectedEntries.length,
      totalNominal: sum,
    };
  }, [entries.length, previewData, selectedEntries]);

  const invalidEntryError = useMemo(() => {
    for (const item of selectedEntries) {
      if (item.chosenNominal <= 0) {
        return `Nominal diambil untuk ${item.no_dokumen || item.kode_promo} harus lebih dari 0.`;
      }
      if (item.chosenNominal > item.remaining_nominal + 0.01) {
        return `Nominal ${item.no_dokumen || item.kode_promo} (${formatRupiah(item.chosenNominal)}) melebihi sisa kwitansi (${formatRupiah(item.remaining_nominal)}).`;
      }
    }
    return null;
  }, [selectedEntries]);

  const allFilteredChecked =
    filteredEntries.length > 0 &&
    filteredEntries.every((e) => selections[e.entri_id]?.checked);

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
      const nextSelections: Record<string, EntrySelection> = {};
      for (const item of data.entries ?? []) {
        nextSelections[item.entri_id] = {
          checked: true,
          nominal: String(item.remaining_nominal),
        };
      }
      setSelections(nextSelections);
      setEntrySearch("");
      if (data.total_kwitansi_tersedia === 0) {
        setErrorMsg("Belum ada kwitansi berstatus disetujui dengan sisa dana yang siap diproses untuk periode ini.");
      }
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Gagal memuat preview kwitansi."));
    } finally {
      setIsPreviewing(false);
    }
  };

  const toggleAllFiltered = () => {
    const targetState = !allFilteredChecked;
    setSelections((prev) => {
      const next = { ...prev };
      for (const e of filteredEntries) {
        next[e.entri_id] = {
          checked: targetState,
          nominal: prev[e.entri_id]?.nominal ?? String(e.remaining_nominal),
        };
      }
      return next;
    });
  };

  const handleExecute = async () => {
    if (!periodeMonth) return;
    if (entries.length > 0 && selectedEntries.length === 0) {
      setErrorMsg("Pilih minimal 1 kwitansi untuk di-generate.");
      return;
    }
    if (invalidEntryError) {
      setErrorMsg(invalidEntryError);
      return;
    }
    setErrorMsg(null);
    setIsGenerating(true);
    try {
      const payload =
        entries.length > 0
          ? {
              periode_month: periodeMonth,
              selected_entries: selectedEntries.map((e) => ({
                entri_id: e.entri_id,
                nominal: e.chosenNominal,
              })),
            }
          : { periode_month: periodeMonth };

      const res = await executeGenerateRealisasi(payload);
      setSuccessMsg(res.message || "Realisasi berhasil di-generate!");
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
      <div className="relative flex max-h-[90vh] w-full max-w-4xl flex-col rounded-2xl border border-neutral-200 bg-white p-6 dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex items-center justify-between border-b border-neutral-100 pb-4 dark:border-neutral-800">
          <div className="flex items-center gap-3">
            <div className="flex size-10 items-center justify-center rounded-xl bg-primary-50 text-primary-600 dark:bg-primary-950/50 dark:text-primary-400">
              <Layers className="size-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-neutral-900 dark:text-white">
                Generate Realisasi dari Kwitansi
              </h2>
              <p className="text-xs text-neutral-500 dark:text-neutral-400">
                Pilih, eliminasi jika tidak diperlukan, atau sesuaikan nominal kwitansi yang akan diakumulasikan ke 1 Realisasi.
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

        <div className="mt-4 flex-1 space-y-4 overflow-y-auto pr-1">
          {errorMsg && (
            <div className="flex items-center gap-2 rounded-xl bg-danger-50 p-3 text-xs text-danger-700 dark:bg-danger-950/30 dark:text-danger-300">
              <AlertCircle className="size-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          {successMsg && (
            <div className="flex items-center gap-2 rounded-xl bg-success-50 p-3 text-xs text-success-700 dark:bg-success-950/30 dark:text-success-300">
              <CheckCircle2 className="size-4 shrink-0" />
              <span>{successMsg}</span>
            </div>
          )}

          <div>
            <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
              Periode Bulan (Format YYYY-MM)
            </label>
            <div className="flex flex-wrap gap-2">
              <Input
                type="month"
                value={periodeMonth}
                onChange={(e) => {
                  setPeriodeMonth(e.target.value);
                  setPreviewData(null);
                  setSelections({});
                }}
                className="max-w-xs text-sm"
              />
              <Button
                type="button"
                variant="secondary"
                onClick={handlePreview}
                disabled={isPreviewing || isGenerating}
                className="flex items-center gap-2 whitespace-nowrap"
              >
                {isPreviewing ? (
                  <Loader2 className="size-4 animate-spin" />
                ) : (
                  <Sparkles className="size-4 text-primary-500" />
                )}
                <span>Lihat Preview</span>
              </Button>
            </div>
          </div>

          {previewData && (
            <div className="space-y-3 rounded-xl border border-neutral-200 bg-neutral-50/70 p-4 dark:border-neutral-800 dark:bg-neutral-800/40">
              <div className="grid grid-cols-1 gap-3 text-center sm:grid-cols-3">
                <div className="rounded-lg border border-neutral-200/70 bg-white p-2.5 dark:border-neutral-800 dark:bg-neutral-900">
                  <div className="text-xs text-neutral-500">Program Terpilih</div>
                  <div className="text-lg font-bold text-neutral-900 dark:text-white">
                    {selectedStats.programCount}
                  </div>
                </div>
                <div className="rounded-lg border border-neutral-200/70 bg-white p-2.5 dark:border-neutral-800 dark:bg-neutral-900">
                  <div className="text-xs text-neutral-500">Kwitansi Dipilih / Tersedia</div>
                  <div className="text-lg font-bold text-neutral-900 dark:text-white">
                    {selectedStats.kwitansiCount} / {previewData.total_kwitansi_tersedia}
                  </div>
                </div>
                <div className="rounded-lg border border-neutral-200/70 bg-white p-2.5 dark:border-neutral-800 dark:bg-neutral-900">
                  <div className="text-xs text-neutral-500">Total Akumulasi Realisasi</div>
                  <div className="text-lg font-bold text-primary-600 dark:text-primary-400">
                    {formatRupiah(selectedStats.totalNominal)}
                  </div>
                </div>
              </div>

              {entries.length > 0 && (
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="relative w-full max-w-sm">
                      <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-neutral-400" />
                      <input
                        type="text"
                        value={entrySearch}
                        onChange={(e) => setEntrySearch(e.target.value)}
                        placeholder="Cari kode promo, outlet, atau no. dokumen..."
                        className="h-8 w-full rounded-lg border border-neutral-200 bg-white pl-8 pr-3 text-xs text-neutral-800 focus:border-primary-500 focus:outline-none dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100"
                      />
                    </div>
                    <button
                      type="button"
                      onClick={toggleAllFiltered}
                      className="text-xs font-medium text-primary-600 hover:underline dark:text-primary-400"
                    >
                      {allFilteredChecked ? "Batalkan Semua" : "Pilih Semua"}
                    </button>
                  </div>

                  <div className="max-h-64 overflow-auto rounded-lg border border-neutral-200/80 bg-white dark:border-neutral-700/70 dark:bg-neutral-900">
                    <table className="w-full min-w-[680px] text-left text-xs">
                      <thead className="sticky top-0 z-10 bg-neutral-100 text-neutral-600 dark:bg-neutral-800 dark:text-neutral-300">
                        <tr>
                          <th className="w-9 p-2 text-center">
                            <input
                              type="checkbox"
                              checked={allFilteredChecked}
                              onChange={toggleAllFiltered}
                              aria-label="Pilih semua kwitansi"
                            />
                          </th>
                          <th className="p-2">Program Promo</th>
                          <th className="p-2">Outlet & No. Dokumen</th>
                          <th className="p-2 text-right">Sisa Kwitansi</th>
                          <th className="w-40 p-2 text-right">Nominal Diambil</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-neutral-100 dark:divide-neutral-800">
                        {filteredEntries.map((entry) => {
                          const sel = selections[entry.entri_id] ?? {
                            checked: true,
                            nominal: String(entry.remaining_nominal),
                          };
                          return (
                            <tr
                              key={entry.entri_id}
                              className={
                                sel.checked
                                  ? "bg-white dark:bg-neutral-900"
                                  : "bg-neutral-50/70 opacity-60 dark:bg-neutral-950/40"
                              }
                            >
                              <td className="p-2 text-center">
                                <input
                                  type="checkbox"
                                  checked={sel.checked}
                                  onChange={(e) =>
                                    setSelections((prev) => ({
                                      ...prev,
                                      [entry.entri_id]: {
                                        checked: e.target.checked,
                                        nominal:
                                          prev[entry.entri_id]?.nominal ??
                                          String(entry.remaining_nominal),
                                      },
                                    }))
                                  }
                                />
                              </td>
                              <td className="p-2">
                                <div className="font-mono font-semibold text-neutral-900 dark:text-white">
                                  {entry.kode_promo || "-"}
                                </div>
                                <div className="max-w-[180px] truncate text-[11px] text-neutral-500">
                                  {entry.nama_promo || "-"}
                                </div>
                              </td>
                              <td className="p-2">
                                <div className="font-medium text-neutral-800 dark:text-neutral-200">
                                  {entry.outlet_name || "-"}
                                </div>
                                <div className="text-[11px] text-neutral-500">
                                  {entry.no_dokumen || "Tanpa No. Dokumen"}
                                </div>
                              </td>
                              <td className="p-2 text-right font-mono">
                                <div className="font-semibold text-neutral-800 dark:text-neutral-200">
                                  {formatRupiah(entry.remaining_nominal)}
                                </div>
                                {(entry.already_realized > 0 || entry.direct_claimed > 0) && (
                                  <div className="text-[10px] text-neutral-500">
                                    dari {formatRupiah(entry.nominal_kwitansi)}
                                  </div>
                                )}
                              </td>
                              <td className="p-2 text-right">
                                <input
                                  type="number"
                                  min="0"
                                  max={entry.remaining_nominal}
                                  step="any"
                                  disabled={!sel.checked}
                                  value={sel.nominal}
                                  onChange={(e) =>
                                    setSelections((prev) => ({
                                      ...prev,
                                      [entry.entri_id]: {
                                        checked: prev[entry.entri_id]?.checked ?? true,
                                        nominal: e.target.value,
                                      },
                                    }))
                                  }
                                  className="h-8 w-full rounded-md border border-neutral-200 bg-white px-2 text-right font-mono text-xs text-neutral-900 focus:border-primary-500 focus:outline-none disabled:bg-neutral-100 dark:border-neutral-700 dark:bg-neutral-950 dark:text-neutral-100"
                                />
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {invalidEntryError && (
                <div className="rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-xs text-amber-800 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-300">
                  {invalidEntryError}
                </div>
              )}

              {previewData.budget_errors && previewData.budget_errors.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50/80 p-3 text-xs text-amber-800 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-300">
                  <div className="flex items-center gap-1.5 font-semibold">
                    <AlertCircle className="size-4 shrink-0" />
                    <span>
                      Catatan Plafon Awal ({previewData.budget_errors.length} program melebihi budget jika diambil seluruhnya — eliminasi atau kurangi nominal jika perlu):
                    </span>
                  </div>
                  <ul className="mt-1.5 list-inside list-disc space-y-0.5">
                    {previewData.budget_errors.map((err, idx) => (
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
            disabled={
              !previewData ||
              previewData.total_kwitansi_tersedia === 0 ||
              isGenerating ||
              (entries.length > 0 && selectedEntries.length === 0) ||
              Boolean(invalidEntryError)
            }
            className="flex items-center gap-2 whitespace-nowrap"
          >
            {isGenerating ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <ChevronRight className="size-4" />
            )}
            <span>Generate Realisasi ({selectedStats.kwitansiCount})</span>
          </Button>
        </div>
      </div>
    </div>
  );
}
