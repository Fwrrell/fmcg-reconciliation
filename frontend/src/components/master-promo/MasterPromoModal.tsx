import { useState, useEffect } from "react";
import { Loader2, Plus, Save } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Button } from "@/components/ui/button";
import {
  createMasterPromo,
  updateMasterPromo,
  type MasterPromoPayload,
} from "@/services/promo";
import { type MasterPromo } from "@/types/promo";

export interface MasterPromoModalProps {
  open: boolean;
  onClose: () => void;
  divisionId: string;
  promo?: MasterPromo | null; // If null, mode is Create; else Edit
  onSuccess: () => void;
}

const PROMO_CATEGORIES = [
  { value: "OFF_INVOICE", label: "OFF INVOICE (Tradisional/Distribusi)" },
  { value: "ON_INVOICE", label: "ON INVOICE (Monitoring FCID - Master Saja)" },
  { value: "CASH", label: "CASH (Biro Promosi / Vermis GT)" },
  { value: "RETUR", label: "RETUR (Nota Retur Digital Bulanan)" },
  { value: "REMOVAL", label: "REMOVAL (Sewa Rak & Display Bulanan)" },
];

export function MasterPromoModal({
  open,
  onClose,
  divisionId,
  promo,
  onSuccess,
}: MasterPromoModalProps) {
  const isEdit = Boolean(promo?.id);

  const [kodePromo, setKodePromo] = useState("");
  const [namaPromo, setNamaPromo] = useState("");
  const [jenisPromo, setJenisPromo] = useState("OFF_INVOICE");
  const [periodeType, setPeriodeType] = useState<"MONTH" | "RANGE">("MONTH");
  const [periodeMonth, setPeriodeMonth] = useState("");
  const [periodeStart, setPeriodeStart] = useState("");
  const [periodeEnd, setPeriodeEnd] = useState("");
  const [isPpnIncluded, setIsPpnIncluded] = useState(true);
  const [ppnRate, setPpnRate] = useState<number>(11);
  const [budgetGross, setBudgetGross] = useState<number | "">("");
  const [budgetDpp, setBudgetDpp] = useState<number | "">("");
  const [budgetSoft, setBudgetSoft] = useState<number | "">("");
  const [allowMultiEntri, setAllowMultiEntri] = useState(false);
  const [unlimitedEntri, setUnlimitedEntri] = useState(false);
  const [maxEntri, setMaxEntri] = useState<number | "">(2);
  const [isBudgetLocked, setIsBudgetLocked] = useState(false);

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      if (promo) {
        setKodePromo(promo.kode_promo || "");
        setNamaPromo(promo.nama_promo || "");
        setJenisPromo(promo.jenis_promo || "OFF_INVOICE");
        setPeriodeType(promo.periode_type === "RANGE" ? "RANGE" : "MONTH");
        setPeriodeMonth(promo.periode_month || "");
        setPeriodeStart(promo.periode_start ? promo.periode_start.slice(0, 10) : "");
        setPeriodeEnd(promo.periode_end ? promo.periode_end.slice(0, 10) : "");
        setIsPpnIncluded(promo.is_ppn_included ?? true);
        setPpnRate(promo.ppn_rate ?? 11);
        setBudgetGross(promo.budget_gross != null ? promo.budget_gross : "");
        setBudgetDpp(promo.budget_dpp != null ? promo.budget_dpp : "");
        setBudgetSoft(promo.budget_soft != null ? promo.budget_soft : "");
        const multi = Boolean(promo.allow_multi_entri);
        setAllowMultiEntri(multi);
        if (multi) {
          setUnlimitedEntri(promo.max_entri == null);
          setMaxEntri(promo.max_entri != null ? promo.max_entri : 2);
        } else {
          setUnlimitedEntri(false);
          setMaxEntri(promo.max_entri ?? 1);
        }
        setIsBudgetLocked(Boolean(promo.is_budget_locked));
      } else {
        setKodePromo("");
        setNamaPromo("");
        setJenisPromo("OFF_INVOICE");
        setPeriodeType("MONTH");
        setPeriodeMonth("");
        setPeriodeStart("");
        setPeriodeEnd("");
        setIsPpnIncluded(true);
        setPpnRate(11);
        setBudgetGross("");
        setBudgetDpp("");
        setBudgetSoft("");
        setAllowMultiEntri(false);
        setUnlimitedEntri(false);
        setMaxEntri(2);
        setIsBudgetLocked(false);
      }
      setError(null);
    }
  }, [open, promo]);

  const handleGrossChange = (raw: string) => {
    if (raw === "") {
      setBudgetGross("");
      setBudgetDpp("");
      return;
    }
    const val = Number(raw);
    if (Number.isNaN(val)) return;
    setBudgetGross(val);
    setIsBudgetLocked(val > 0);
    const dpp = isPpnIncluded
      ? Math.round((val / (1 + ppnRate / 100)) * 100) / 100
      : val;
    setBudgetDpp(dpp);
  };

  const handleDppChange = (raw: string) => {
    if (raw === "") {
      setBudgetDpp("");
      setBudgetGross("");
      return;
    }
    const val = Number(raw);
    if (Number.isNaN(val)) return;
    setBudgetDpp(val);
    setIsBudgetLocked(val > 0);
    const gross = isPpnIncluded
      ? Math.round(val * (1 + ppnRate / 100) * 100) / 100
      : val;
    setBudgetGross(gross);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!kodePromo.trim()) {
      setError("Kode promo wajib diisi.");
      return;
    }
    if (!namaPromo.trim()) {
      setError("Nama promo wajib diisi.");
      return;
    }

    const activeCount = promo?.entri_count ?? 0;
    if (!allowMultiEntri && activeCount > 1) {
      setError(
        `Program ini sudah memiliki ${activeCount} entri aktif sehingga Multi-Entri tidak dapat dimatikan.`,
      );
      return;
    }
    if (allowMultiEntri && !unlimitedEntri) {
      const capNum = Number(maxEntri);
      if (!Number.isInteger(capNum) || capNum < 1) {
        setError("Maksimal entri promo harus berupa bilangan bulat minimal 1.");
        return;
      }
      if (capNum < activeCount) {
        setError(
          `Maksimal entri (${capNum}) tidak boleh lebih kecil dari entri aktif saat ini (${activeCount}).`,
        );
        return;
      }
    }

    setSaving(true);
    setError(null);

    const payload: MasterPromoPayload = {
      division_id: divisionId,
      kode_promo: kodePromo.trim(),
      nama_promo: namaPromo.trim(),
      jenis_promo: jenisPromo,
      periode_type: periodeType,
      periode_month: periodeType === "MONTH" ? periodeMonth || null : null,
      periode_start: periodeType === "RANGE" ? periodeStart || null : null,
      periode_end: periodeType === "RANGE" ? periodeEnd || null : null,
      is_ppn_included: isPpnIncluded,
      allow_multi_entri: allowMultiEntri,
      max_entri: allowMultiEntri
        ? unlimitedEntri
          ? null
          : Number(maxEntri)
        : 1,
      is_budget_locked: isBudgetLocked,
      budget_gross:
        !isBudgetLocked && isEdit
          ? undefined
          : budgetGross === ""
            ? null
            : Number(budgetGross),
      budget_dpp:
        !isBudgetLocked && isEdit
          ? undefined
          : budgetDpp === ""
            ? null
            : Number(budgetDpp),
      budget_soft: budgetSoft === "" ? null : Number(budgetSoft),
    };

    try {
      if (isEdit && promo) {
        await updateMasterPromo(promo.id, payload);
      } else {
        await createMasterPromo(payload);
      }
      onSuccess();
      onClose();
    } catch (err: any) {
      const msg =
        err?.response?.data?.message ||
        err?.response?.data?.error?.message ||
        err?.message ||
        "Gagal menyimpan data master promo.";
      setError(msg);
    } finally {
      setSaving(false);
    }
  };

  return (
    <SettleModal
      open={open}
      onClose={() => {
        if (!saving) onClose();
      }}
      title={isEdit ? "Edit Master Promo" : "Tambah Master Promo"}
      description={
        isEdit
          ? `Perbarui informasi kode promo ${promo?.kode_promo}`
          : "Daftarkan kode promo baru pada divisi aktif."
      }
      size="lg"
      footer={
        <div className="flex w-full items-center justify-between">
          <Button
            type="button"
            variant="outline"
            onClick={onClose}
            disabled={saving}
          >
            Batal
          </Button>
          <Button
            type="button"
            variant="default"
            disabled={saving}
            onClick={handleSubmit}
          >
            {saving ? (
              <>
                <Loader2 className="mr-1.5 size-4 animate-spin" />
                Menyimpan...
              </>
            ) : isEdit ? (
              <>
                <Save className="mr-1.5 size-4" />
                Simpan Perubahan
              </>
            ) : (
              <>
                <Plus className="mr-1.5 size-4" />
                Buat Master Promo
              </>
            )}
          </Button>
        </div>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-4 py-1">
        {error && (
          <div className="rounded-lg bg-[var(--status-rejected-tint)] p-3 text-xs text-[var(--status-rejected-text)]">
            {error}
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="text-xs font-medium text-ink-11">
              Kode Promo *
            </label>
            <input
              type="text"
              value={kodePromo}
              onChange={(e) => setKodePromo(e.target.value.toUpperCase())}
              placeholder="cth: PR-2026-05-001"
              disabled={isEdit}
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 font-mono text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)] disabled:bg-ink-3"
              required
            />
          </div>

          <div>
            <label className="text-xs font-medium text-ink-11">
              Kategori / Jenis Promo *
            </label>
            <select
              value={jenisPromo}
              onChange={(e) => setJenisPromo(e.target.value)}
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            >
              {PROMO_CATEGORIES.map((cat) => (
                <option key={cat.value} value={cat.value}>
                  {cat.label}
                </option>
              ))}
            </select>
          </div>

          <div className="sm:col-span-2">
            <label className="text-xs font-medium text-ink-11">
              Nama Promo / Keterangan *
            </label>
            <input
              type="text"
              value={namaPromo}
              onChange={(e) => setNamaPromo(e.target.value)}
              placeholder="cth: Program Diskon Ramadhan GT Kino"
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
              required
            />
          </div>

          <div>
            <label className="text-xs font-medium text-ink-11">
              Tipe Periode
            </label>
            <select
              value={periodeType}
              onChange={(e) =>
                setPeriodeType(e.target.value as "MONTH" | "RANGE")
              }
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            >
              <option value="MONTH">Bulanan (Month)</option>
              <option value="RANGE">Rentang Tanggal (Date Range)</option>
            </select>
          </div>

          {periodeType === "MONTH" ? (
            <div>
              <label className="text-xs font-medium text-ink-11">
                Bulan Periode
              </label>
              <input
                type="month"
                value={periodeMonth}
                onChange={(e) => setPeriodeMonth(e.target.value)}
                className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
              />
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-xs font-medium text-ink-11">Mulai</label>
                <input
                  type="date"
                  value={periodeStart}
                  onChange={(e) => setPeriodeStart(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-ink-11">Selesai</label>
                <input
                  type="date"
                  value={periodeEnd}
                  onChange={(e) => setPeriodeEnd(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none"
                />
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="text-xs font-medium text-ink-11">
                Budget Gross / Plafon (Rp)
              </label>
              <input
                type="number"
                min="0"
                step="any"
                value={budgetGross}
                onChange={(e) => handleGrossChange(e.target.value)}
                placeholder="cth: 55500000"
                className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
              />
            </div>

            <div>
              <label className="text-xs font-medium text-ink-11">
                Budget DPP (Rp)
              </label>
              <input
                type="number"
                min="0"
                step="any"
                value={budgetDpp}
                onChange={(e) => handleDppChange(e.target.value)}
                placeholder="cth: 50000000"
                className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
              />
            </div>
          </div>

          <div className="sm:col-span-2 flex items-center gap-2">
            <input
              id="master-ppn-inc"
              type="checkbox"
              checked={isPpnIncluded}
              onChange={(e) => {
                const checked = e.target.checked;
                setIsPpnIncluded(checked);
                if (budgetGross !== "") {
                  const val = Number(budgetGross);
                  setBudgetDpp(
                    checked ? Math.round((val / (1 + ppnRate / 100)) * 100) / 100 : val
                  );
                }
              }}
              className="h-4 w-4 rounded border-line"
            />
            <label htmlFor="master-ppn-inc" className="text-xs text-ink-10">
              Budget Gross sudah termasuk PPN ({ppnRate}%). Kosongkan budget bila program tanpa plafon.
            </label>
          </div>

          <div className="sm:col-span-2 rounded-xl border border-line bg-ink-2/30 p-3.5 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-xs font-semibold text-ink-12">
                  Pembayaran Bertahap &amp; Batas Entri Promo
                </p>
                <p className="mt-0.5 text-[11px] text-ink-10">
                  Secara default 1 Master Promo hanya menerima 1 Entri Promo. Aktifkan opsi di bawah jika program ini menerima entri bertahap (misal pembayaran Cash berkali-kali).
                </p>
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs text-ink-12 cursor-pointer">
              <input
                type="checkbox"
                checked={allowMultiEntri}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setAllowMultiEntri(checked);
                  if (checked && !unlimitedEntri && (maxEntri === "" || Number(maxEntri) < 2)) {
                    setMaxEntri(Math.max(2, promo?.entri_count ?? 2));
                  }
                }}
                className="h-4 w-4 rounded border-line"
              />
              <span>
                Izinkan lebih dari 1 Entri Promo (tampilkan di autocomplete Entri Promo)
              </span>
            </label>

            {allowMultiEntri && (
              <div className="grid gap-3 sm:grid-cols-2 pl-6">
                <div>
                  <label className="text-xs font-medium text-ink-11">
                    Maksimal Entri Promo
                  </label>
                  <input
                    type="number"
                    min={Math.max(1, promo?.entri_count ?? 1)}
                    step={1}
                    disabled={unlimitedEntri}
                    value={unlimitedEntri ? "" : maxEntri}
                    onChange={(e) =>
                      setMaxEntri(e.target.value === "" ? "" : Number(e.target.value))
                    }
                    placeholder="cth: 3"
                    className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)] disabled:bg-ink-3"
                  />
                  {promo?.entri_count != null && promo.entri_count > 0 && (
                    <p className="mt-1 text-[11px] text-ink-9">
                      Saat ini terpakai: {promo.entri_count} entri aktif.
                    </p>
                  )}
                </div>

                <div className="flex items-center pt-5">
                  <label className="flex items-center gap-2 text-xs text-ink-11 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={unlimitedEntri}
                      onChange={(e) => setUnlimitedEntri(e.target.checked)}
                      className="h-4 w-4 rounded border-line"
                    />
                    <span>Tanpa batas jumlah entri (∞)</span>
                  </label>
                </div>
              </div>
            )}

            <label className="flex items-center gap-2 text-xs text-ink-11 cursor-pointer">
              <input
                type="checkbox"
                checked={isBudgetLocked}
                onChange={(e) => setIsBudgetLocked(e.target.checked)}
                className="h-4 w-4 rounded border-line"
              />
              <span>
                Kunci nilai Budget sebagai plafon tetap (jika dimatikan, budget mengikuti akumulasi otomatis dari entri aktif)
              </span>
            </label>
          </div>

          <div className="sm:col-span-2">
            <label className="text-xs font-medium text-ink-11">
              Budget Soft Claim (Plafon Rp)
            </label>
            <input
              type="number"
              min="0"
              step="any"
              value={budgetSoft}
              onChange={(e) =>
                setBudgetSoft(e.target.value === "" ? "" : Number(e.target.value))
              }
              placeholder="cth: 15000000"
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
          </div>
        </div>
      </form>
    </SettleModal>
  );
}
