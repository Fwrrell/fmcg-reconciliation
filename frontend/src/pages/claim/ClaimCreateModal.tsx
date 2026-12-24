import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { X, Plus, Trash2, Calculator, AlertCircle, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { SearchableSelect } from "@/components/ui/searchable-select";
import { createClaim, type CreateClaimPayload } from "@/services/claim";
import { searchMasterPromos } from "@/services/promo";
import { formatRupiah } from "@/lib/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { getApiErrorMessage } from "@/lib/errors";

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
  const [tglClaim, setTglClaim] = useState(new Date().toISOString().slice(0, 10));
  const [periodeClaim, setPeriodeClaim] = useState(new Date().toISOString().slice(0, 7));
  const [dppInput, setDppInput] = useState<string>("");
  const [ppnInput, setPpnInput] = useState<string>("");
  const [pphInput, setPphInput] = useState<string>("");

  const parsedDpp = dppInput.trim() !== "" ? Number(dppInput) : NaN;
  const dpp = Number.isFinite(parsedDpp) && parsedDpp >= 0 ? roundMoney(parsedDpp) : 0;
  const parsedPpn = ppnInput.trim() !== "" ? Number(ppnInput) : 0;
  const ppn = Number.isFinite(parsedPpn) && parsedPpn >= 0 ? roundMoney(parsedPpn) : 0;
  const parsedPph = pphInput.trim() !== "" ? Number(pphInput) : NaN;
  const pph = Number.isFinite(parsedPph) && parsedPph >= 0 ? roundMoney(parsedPph) : 0;

  // Program links (D5 Multi-promo support)
  const [selectedPrograms, setSelectedPrograms] = useState<{ promo_id: string; nominal: string }[]>([
    { promo_id: "", nominal: "" },
  ]);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Fetch assignable promos for claim creation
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

  // Calculate DPP, PPN, manual PPh and formula D7
  const handleDppChange = (val: string) => {
    setDppInput(val);
    const numeric = val.trim() !== "" ? Number(val) : NaN;
    if (Number.isFinite(numeric) && numeric >= 0) {
      setPpnInput(String(roundMoney(numeric * 0.11)));
    } else if (val.trim() === "") {
      setPpnInput("");
    }
  };

  const totalClaim = useMemo(() => {
    return Math.max(0, roundMoney(dpp + ppn - pph));
  }, [dpp, ppn, pph]);

  const totalAllocated = useMemo(() => {
    return roundMoney(
      selectedPrograms.reduce((sum, p) => {
        const nominal = p.nominal.trim() !== "" ? Number(p.nominal) : 0;
        return sum + (Number.isFinite(nominal) ? nominal : 0);
      }, 0)
    );
  }, [selectedPrograms]);

  const sisaClaim = roundMoney(totalClaim - totalAllocated);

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
    if (!Number.isFinite(parsedDpp) || parsedDpp <= 0) {
      setErrorMsg("DPP harus diisi angka lebih besar dari 0.");
      return;
    }
    if (ppnInput.trim() !== "" && (!Number.isFinite(parsedPpn) || parsedPpn < 0)) {
      setErrorMsg("Nominal PPN tidak valid atau bernilai negatif.");
      return;
    }
    if (pphInput.trim() === "" || Number.isNaN(parsedPph) || parsedPph < 0) {
      setErrorMsg("Nominal PPh wajib diisi (isi 0 jika tidak ada PPh).");
      return;
    }
    if (selectedPrograms.length === 0) {
      setErrorMsg("Minimal harus memilih 1 program promo.");
      return;
    }
    const parsedPrograms: { promo_id: string; nominal: number; is_primary: boolean }[] = [];
    for (let i = 0; i < selectedPrograms.length; i++) {
      const p = selectedPrograms[i];
      if (!p.promo_id) {
        setErrorMsg(`Pilih program promo pada baris ke-${i + 1}.`);
        return;
      }
      const nominal = p.nominal.trim() !== "" ? Number(p.nominal) : NaN;
      if (!Number.isFinite(nominal) || nominal <= 0) {
        setErrorMsg(`Nominal program pada baris ke-${i + 1} harus diisi angka lebih dari 0.`);
        return;
      }
      const matched = promos?.find((item) => item.id === p.promo_id);
      if (
        matched &&
        matched.budget_gross != null &&
        matched.budget_gross > 0 &&
        typeof matched.claim_remaining === "number" &&
        nominal > matched.claim_remaining + 0.01
      ) {
        setErrorMsg(
          `Nominal klaim promo ${matched.kode_promo} (${formatRupiah(nominal)}) melebihi sisa kuota claim (${formatRupiah(matched.claim_remaining)}).`
        );
        return;
      }
      parsedPrograms.push({
        promo_id: p.promo_id,
        nominal: roundMoney(nominal),
        is_primary: i === 0,
      });
    }
    if (Math.abs(totalAllocated - totalClaim) > 0.01) {
      setErrorMsg(
        `Total alokasi program (${formatRupiah(totalAllocated)}) harus sama dengan Total Claim (${formatRupiah(totalClaim)}).`
      );
      return;
    }

    setErrorMsg(null);
    setIsSubmitting(true);
    try {
      const payload: CreateClaimPayload = {
        division_id: activeDivisionId,
        no_claim: noClaim.trim(),
        tgl_claim: tglClaim,
        periode_claim: periodeClaim,
        dpp,
        ppn,
        pph,
        ppn_amount: ppn,
        pph_amount: pph,
        total_claim: totalClaim,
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
      <div className="relative max-h-[90vh] w-full max-w-2xl overflow-y-auto overflow-x-hidden rounded-2xl border border-neutral-200 bg-white p-6 shadow-2xl dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex items-center justify-between border-b border-neutral-100 pb-4 dark:border-neutral-800">
          <div>
            <h2 className="text-lg font-bold text-neutral-900 dark:text-white">
              Buat Pengajuan Klaim Baru
            </h2>
            <p className="text-xs text-neutral-500">
              Formula D7 terstandarisasi: Total Claim = DPP + PPN - PPh.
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

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
              Nomor Claim *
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
                Tanggal Claim *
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
                Periode Claim (YYYY-MM) *
              </label>
              <Input
                type="month"
                value={periodeClaim}
                onChange={(e) => setPeriodeClaim(e.target.value)}
                required
              />
            </div>
          </div>

          {/* D7 Financial Breakdown */}
          <div className="rounded-xl border border-primary-200 bg-primary-50/50 p-4 dark:border-primary-900/50 dark:bg-primary-950/20">
            <div className="flex items-center gap-2 text-xs font-bold text-primary-800 dark:text-primary-300">
              <Calculator className="size-4" />
              <span>Komponen Finansial (Formula: DPP + PPN - PPh)</span>
            </div>

            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs text-neutral-600 dark:text-neutral-400">
                  DPP *
                </label>
                <Input
                  type="number"
                  min="0"
                  step="any"
                  placeholder="0"
                  value={dppInput}
                  onChange={(e) => handleDppChange(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-neutral-600 dark:text-neutral-400">
                  PPN (11%)
                </label>
                <Input
                  type="number"
                  min="0"
                  step="any"
                  value={ppnInput}
                  onChange={(e) => setPpnInput(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-neutral-600 dark:text-neutral-400">
                  Nominal PPh (Rp) *
                </label>
                <Input
                  type="number"
                  min="0"
                  step="any"
                  placeholder="0 (isi 0 jika tidak ada)"
                  value={pphInput}
                  onChange={(e) => setPphInput(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="mt-4 flex items-center justify-between rounded-lg bg-white p-3 shadow-xs dark:bg-neutral-900">
              <span className="text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Total Claim Terhitung:
              </span>
              <span className="font-mono text-lg font-bold text-primary-600 dark:text-primary-400">
                {formatRupiah(totalClaim)}
              </span>
            </div>
          </div>

          {/* Multi-Program Links (D5) */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Program Terkait (Multi-Program)
              </label>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleAddProgram}
                className="h-7 gap-1 px-2 text-xs"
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
              <div className="space-y-2">
                {selectedPrograms.map((prog, idx) => (
                  <div key={idx} className="grid grid-cols-[minmax(0,1fr)_160px_36px] items-center gap-2">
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
                            ? `Sisa claim ${formatRupiah(p.claim_remaining)}`
                            : undefined,
                        keywords: `${p.kode_promo} ${p.nama_promo}`,
                      }))}
                    />
                    <Input
                      type="number"
                      min="0"
                      step="any"
                      placeholder="Nominal dialokasikan"
                      value={prog.nominal}
                      onChange={(e) =>
                        handleProgramChange(idx, "nominal", e.target.value)
                      }
                      className="w-full text-xs"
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
                ))}
              </div>
            )}

            <div className="flex items-center justify-between rounded-lg bg-neutral-50 px-3 py-2 text-xs text-neutral-600 dark:bg-neutral-800 dark:text-neutral-300">
              <span>
                Total dialokasikan:{" "}
                <strong className="font-mono text-neutral-900 dark:text-white">
                  {formatRupiah(totalAllocated)}
                </strong>
              </span>
              <span>
                Sisa:{" "}
                <strong
                  className={`font-mono ${
                    Math.abs(sisaClaim) < 0.01
                      ? "text-success-600 dark:text-success-400"
                      : "text-amber-600 dark:text-amber-400"
                  }`}
                >
                  {formatRupiah(sisaClaim)}
                </strong>
              </span>
            </div>
          </div>

          <div className="flex justify-end gap-3 border-t border-neutral-100 pt-4 dark:border-neutral-800">
            <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
              Batal
            </Button>
            <Button type="submit" variant="default" disabled={isSubmitting}>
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
