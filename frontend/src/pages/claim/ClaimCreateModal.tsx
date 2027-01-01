import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { X, Plus, Trash2, Calculator, AlertCircle, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input, RequiredMark } from "@/components/ui/form";
import { SearchableSelect } from "@/components/ui/searchable-select";
import { handleEnterKeyNavigation } from "@/lib/form-navigation";
import { createClaim, type CreateClaimPayload } from "@/services/claim";
import { searchMasterPromos } from "@/services/promo";
import { PPN_TYPE_LABEL, computeTaxBreakdown, formatRupiah } from "@/lib/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { getApiErrorMessage } from "@/lib/errors";
import type { PpnType } from "@/types/promo";

interface ClaimCreateModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

function roundMoney(value: number) {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

export function ClaimCreateModal({ isOpen, onClose, onSuccess }: ClaimCreateModalProps) {
  const activeDivisionId = useAuthStore((s) => s.activeDivisionId) ?? "";

  const [noClaim, setNoClaim] = useState("");
  const [tglClaim, setTglClaim] = useState(() => new Date().toISOString().slice(0, 10));
  const [periodeClaim, setPeriodeClaim] = useState(() => new Date().toISOString().slice(0, 7));

  const [selectedPrograms, setSelectedPrograms] = useState<{ promo_id: string; nominal: string }[]>([
    { promo_id: "", nominal: "" },
  ]);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: promos } = useQuery({
    queryKey: ["promo-options", activeDivisionId, "claim"],
    queryFn: () =>
      searchMasterPromos(activeDivisionId, "", {
        for_assign: true,
        assign_context: "claim",
        size: 100,
      }),
    enabled: Boolean(activeDivisionId) && isOpen,
  });

  const programTaxRows = useMemo(() => {
    return selectedPrograms.map((row) => {
      const promo = promos?.find((item) => item.id === row.promo_id);
      const rawNom = row.nominal.trim() !== "" ? Number(row.nominal) : 0;
      const nominal = Number.isFinite(rawNom) && rawNom > 0 ? roundMoney(rawNom) : 0;
      const ppnType: PpnType = (promo?.ppn_type as PpnType) || "PPN_KELUARAN";
      const ppnRate = promo?.ppn_rate != null ? Number(promo.ppn_rate) : 11;
      const pphRate = promo?.pph_rate != null ? Number(promo.pph_rate) : 0;
      const breakdown = computeTaxBreakdown(nominal, ppnType, ppnRate, pphRate);
      return {
        promo,
        nominal,
        ppnType,
        ppnRate,
        pphRate,
        breakdown,
      };
    });
  }, [selectedPrograms, promos]);

  const aggregated = useMemo(() => {
    let dpp = 0;
    let ppn = 0;
    let pph = 0;
    let totalClaim = 0;
    let hasDirect = false;
    let hasTanpaPpn = false;
    for (const item of programTaxRows) {
      if (item.nominal <= 0 || !item.promo) continue;
      dpp += item.breakdown.dpp;
      ppn += item.breakdown.ppnClaim;
      pph += item.breakdown.pphAmount;
      totalClaim += item.breakdown.claimTotal;
      if (item.ppnType === "PPN_DIRECT") hasDirect = true;
      if (item.ppnType === "TANPA_PPN") hasTanpaPpn = true;
    }
    return {
      dpp: roundMoney(dpp),
      ppn: roundMoney(ppn),
      pph: roundMoney(pph),
      totalClaim: roundMoney(totalClaim),
      hasDirect,
      hasTanpaPpn,
    };
  }, [programTaxRows]);

  if (!isOpen) return null;

  const handleAddProgram = () => {
    setSelectedPrograms([...selectedPrograms, { promo_id: "", nominal: "" }]);
  };

  const handleRemoveProgram = (idx: number) => {
    setSelectedPrograms(selectedPrograms.filter((_, i) => i !== idx));
  };

  const handleProgramChange = (idx: number, field: "promo_id" | "nominal", val: string) => {
    const updated = [...selectedPrograms];
    updated[idx] = { ...updated[idx], [field]: val };
    setSelectedPrograms(updated);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!noClaim.trim()) {
      setErrorMsg("Nomor claim wajib diisi.");
      return;
    }
    if (selectedPrograms.length === 0) {
      setErrorMsg("Minimal harus memilih 1 program promo.");
      return;
    }
    const parsedPrograms: { promo_id: string; nominal: number; is_primary: boolean }[] = [];
    const seenIds = new Set<string>();
    for (let i = 0; i < selectedPrograms.length; i++) {
      const p = selectedPrograms[i];
      if (!p.promo_id) {
        setErrorMsg(`Pilih program promo pada baris ke-${i + 1}.`);
        return;
      }
      if (seenIds.has(p.promo_id)) {
        setErrorMsg("Program promo yang sama tidak boleh dipilih lebih dari satu kali.");
        return;
      }
      seenIds.add(p.promo_id);
      const nominal = p.nominal.trim() !== "" ? Number(p.nominal) : NaN;
      if (!Number.isFinite(nominal) || nominal <= 0) {
        setErrorMsg(`Nominal dasar pada baris ke-${i + 1} harus lebih besar dari 0.`);
        return;
      }
      const taxRow = programTaxRows[i];
      const matched = taxRow?.promo;
      const requestedDpp = taxRow?.breakdown.dpp ?? roundMoney(nominal);
      if (
        matched &&
        (matched.budget_dpp ?? matched.budget_gross) != null &&
        Number(matched.budget_dpp ?? matched.budget_gross) > 0 &&
        typeof matched.claim_remaining === "number" &&
        requestedDpp > matched.claim_remaining + 0.01
      ) {
        setErrorMsg(
          `DPP klaim promo ${matched.kode_promo} (${formatRupiah(requestedDpp)}) melebihi sisa kuota claim (${formatRupiah(matched.claim_remaining)}).`
        );
        return;
      }
      parsedPrograms.push({
        promo_id: p.promo_id,
        nominal: roundMoney(nominal),
        is_primary: i === 0,
      });
    }

    setErrorMsg(null);
    setIsSubmitting(true);
    try {
      const payload: CreateClaimPayload = {
        division_id: activeDivisionId,
        no_claim: noClaim.trim(),
        tgl_claim: tglClaim,
        periode_claim: periodeClaim,
        programs: parsedPrograms,
      };

      await createClaim(payload);
      onSuccess();
      onClose();
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Gagal membuat klaim baru."));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
      <div className="relative max-h-[90vh] w-full max-w-2xl overflow-y-auto overflow-x-hidden rounded-2xl border border-neutral-200 bg-white p-6 dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex items-center justify-between border-b border-neutral-100 pb-4 dark:border-neutral-800">
          <div>
            <h2 className="text-lg font-bold text-neutral-900 dark:text-white">
              Buat Pengajuan Klaim Baru
            </h2>
            <p className="text-xs text-neutral-500">
              Pajak dihitung otomatis dan read-only dari pengaturan pajak Master Promo terkait.
            </p>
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

        <form
          onSubmit={handleSubmit}
          onKeyDown={handleEnterKeyNavigation}
          className="mt-4 space-y-4"
        >
          <div>
            <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
              Nomor Claim
              <RequiredMark />
            </label>
            <Input
              placeholder="Contoh: CLM-KINO-2026-001"
              value={noClaim}
              onChange={(e) => setNoClaim(e.target.value)}
              required
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Tanggal Claim
                <RequiredMark />
              </label>
              <Input
                type="date"
                value={tglClaim}
                onChange={(e) => setTglClaim(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Periode Claim (YYYY-MM)
                <RequiredMark />
              </label>
              <Input
                type="month"
                value={periodeClaim}
                onChange={(e) => setPeriodeClaim(e.target.value)}
                required
              />
            </div>
          </div>

          {/* Multi-Program Links */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Program Terkait (Multi-Program)
                <RequiredMark />
              </label>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleAddProgram}
                className="h-7 gap-1 px-2 text-xs whitespace-nowrap"
              >
                <Plus className="size-3.5" />
                <span>Tambah Program</span>
              </Button>
            </div>

            {selectedPrograms.length === 0 ? (
              <div className="rounded-lg border border-dashed border-neutral-200 p-3 text-center text-xs text-neutral-500 dark:border-neutral-700">
                Belum ada program yang ditautkan. Klik &quot;Tambah Program&quot; untuk memilih promo.
              </div>
            ) : (
              <div className="space-y-2.5">
                {selectedPrograms.map((prog, idx) => {
                  const taxRow = programTaxRows[idx];
                  const chosen = taxRow?.promo;
                  return (
                    <div
                      key={idx}
                      className="space-y-2 rounded-xl border border-neutral-200/80 bg-neutral-50/50 p-3 dark:border-neutral-800 dark:bg-neutral-800/30"
                    >
                      <div className="grid grid-cols-[minmax(0,1fr)_165px_36px] items-center gap-2">
                        <SearchableSelect
                          value={prog.promo_id}
                          onChange={(val) => handleProgramChange(idx, "promo_id", val)}
                          placeholder="Pilih program promo"
                          searchPlaceholder="Cari kode atau nama promo..."
                          options={(promos ?? []).map((p) => ({
                            value: p.id,
                            label: `${p.kode_promo} - ${p.nama_promo}`,
                            sublabel:
                              typeof p.claim_remaining === "number"
                                ? `Sisa kuota ${formatRupiah(p.claim_remaining)} · ${PPN_TYPE_LABEL[p.ppn_type || "PPN_KELUARAN"]}`
                                : PPN_TYPE_LABEL[p.ppn_type || "PPN_KELUARAN"],
                            keywords: `${p.kode_promo} ${p.nama_promo}`,
                          }))}
                        />
                        <Input
                          type="number"
                          min="0"
                          step="any"
                          placeholder="Nominal dasar (Rp)"
                          value={prog.nominal}
                          onChange={(e) =>
                            handleProgramChange(idx, "nominal", e.target.value)
                          }
                          className="w-full text-xs font-mono"
                        />
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => handleRemoveProgram(idx)}
                          disabled={selectedPrograms.length <= 1}
                          className="text-danger-600 hover:bg-danger-50"
                        >
                          <Trash2 className="size-4" />
                        </Button>
                      </div>

                      {chosen && (
                        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-neutral-200/60 pt-2 text-[11px] text-neutral-600 dark:border-neutral-700/60 dark:text-neutral-300">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="rounded border border-neutral-200 bg-white px-1.5 py-0.5 font-medium dark:border-neutral-700 dark:bg-neutral-900">
                              {PPN_TYPE_LABEL[taxRow.ppnType] || taxRow.ppnType}
                            </span>
                            <span>
                              PPN {taxRow.ppnType === "TANPA_PPN" ? 0 : taxRow.ppnRate}% | PPh {taxRow.pphRate}%
                            </span>
                          </div>
                          {taxRow.nominal > 0 && (
                            <div className="font-mono">
                              DPP {formatRupiah(taxRow.breakdown.dpp)} · PPN{" "}
                              {formatRupiah(taxRow.breakdown.ppnClaim)} · PPh{" "}
                              {formatRupiah(taxRow.breakdown.pphAmount)} · Claim{" "}
                              <strong className="text-neutral-900 dark:text-white">
                                {formatRupiah(taxRow.breakdown.claimTotal)}
                              </strong>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Read-Only Tax & Claim Total Summary */}
          <div className="rounded-xl border border-primary-200 bg-primary-50/50 p-4 dark:border-primary-900/50 dark:bg-primary-950/20">
            <div className="flex items-center gap-2 text-xs font-bold text-primary-800 dark:text-primary-300">
              <Calculator className="size-4" />
              <span>Ringkasan Pajak &amp; Total Claim (Otomatis &amp; Read-Only)</span>
            </div>

            <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              <div className="rounded-lg border border-neutral-200/80 bg-white p-2.5 dark:border-neutral-800 dark:bg-neutral-900">
                <div className="text-[11px] text-neutral-500">Total DPP</div>
                <div className="mt-0.5 font-mono text-xs font-semibold text-neutral-900 dark:text-white">
                  {formatRupiah(aggregated.dpp)}
                </div>
              </div>
              <div className="rounded-lg border border-neutral-200/80 bg-white p-2.5 dark:border-neutral-800 dark:bg-neutral-900">
                <div className="text-[11px] text-neutral-500">Total PPN (+)</div>
                <div className="mt-0.5 font-mono text-xs font-semibold text-neutral-900 dark:text-white">
                  {formatRupiah(aggregated.ppn)}
                </div>
              </div>
              <div className="rounded-lg border border-neutral-200/80 bg-white p-2.5 dark:border-neutral-800 dark:bg-neutral-900">
                <div className="text-[11px] text-neutral-500">Total PPh (-)</div>
                <div className="mt-0.5 font-mono text-xs font-semibold text-danger-600">
                  {formatRupiah(aggregated.pph)}
                </div>
              </div>
              <div className="rounded-lg border border-primary-300 bg-white p-2.5 dark:border-primary-800 dark:bg-neutral-900">
                <div className="text-[11px] font-semibold text-primary-700 dark:text-primary-300">
                  Total Claim
                </div>
                <div className="mt-0.5 font-mono text-sm font-bold text-primary-600 dark:text-primary-400">
                  {formatRupiah(aggregated.totalClaim)}
                </div>
              </div>
            </div>

            {aggregated.hasDirect && (
              <p className="mt-2.5 text-[11px] text-amber-700 dark:text-amber-300">
                Baris bertipe PPN Direct tidak menambah PPN di Claim (PPN Claim Rp 0; Total Claim = DPP + PPN Info - PPh), sementara pengurangan kuota program memakai DPP murni.
              </p>
            )}
            {aggregated.hasTanpaPpn && (
              <p className="mt-1.5 text-[11px] text-ink-10">
                Baris bertipe Tanpa PPN tidak dikenakan PPN (PPN Claim Rp 0; Total Claim = DPP - PPh).
              </p>
            )}
          </div>

          <div className="flex justify-end gap-3 border-t border-neutral-100 pt-4 dark:border-neutral-800">
            <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
              Batal
            </Button>
            <Button type="submit" variant="default" disabled={isSubmitting} className="whitespace-nowrap">
              {isSubmitting ? (
                <Loader2 className="mr-2 size-4 animate-spin" />
              ) : null}
              <span>Simpan Draf Claim</span>
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
