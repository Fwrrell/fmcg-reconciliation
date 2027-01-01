import { useState, useEffect } from "react";
import { Loader2, RefreshCw } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import { updatePromoEntry, type PromoEntryDetail } from "@/services/promo";
import { getTaxOptions, type PphRateItem, type TaxOptionPpnType } from "@/services/admin";
import { PPN_TYPE_OPTIONS, computeTaxBreakdown, formatRupiah } from "@/lib/promo";
import type { PpnType } from "@/types/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { Button } from "@/components/ui/button";
import { RequiredMark } from "@/components/ui/form";
import { handleEnterKeyNavigation } from "@/lib/form-navigation";

export interface EditPromoEntryModalProps {
  open: boolean;
  onClose: () => void;
  entry: PromoEntryDetail;
  onSuccess: () => void;
}

export function EditPromoEntryModal({
  open,
  onClose,
  entry,
  onSuccess,
}: EditPromoEntryModalProps) {
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";
  const isOffInvoice = entry.jenis_promo === "OFF_INVOICE";

  const [nominal, setNominal] = useState<number>(entry.nominal);
  const [ppnType, setPpnType] = useState<PpnType | "">(entry.ppn_type || "PPN_KELUARAN");
  const [pphRateId, setPphRateId] = useState<string>(entry.pph_rate_id || "");
  const [effectivePpnRate, setEffectivePpnRate] = useState<number>(entry.ppn_rate ?? 11);
  const [pphRates, setPphRates] = useState<PphRateItem[]>([]);
  const [ppnTypes, setPpnTypes] = useState<TaxOptionPpnType[]>(
    PPN_TYPE_OPTIONS.map((o) => ({
      value: o.value,
      label: o.label,
      is_ppn_included: o.value === "PPN_MASUKAN" || o.value === "PPN_DIRECT",
    })),
  );
  const [outletName, setOutletName] = useState(entry.outlet_name || "");
  const [noDokumen, setNoDokumen] = useState(entry.no_dokumen || "");
  const [tglDokumen, setTglDokumen] = useState(entry.tgl_dokumen ? entry.tgl_dokumen.slice(0, 10) : "");
  const [periodeMonth, setPeriodeMonth] = useState(
    entry.periode && entry.periode.length === 7 ? entry.periode : "",
  );
  const [kriteria, setKriteria] = useState(entry.kriteria || "UMUM");

  const [saving, setSaving] = useState(false);
  const [submittingNow, setSubmittingNow] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !divisionId) return;
    let cancelled = false;
    void getTaxOptions(divisionId)
      .then((opts) => {
        if (cancelled) return;
        setEffectivePpnRate(entry.ppn_rate ?? opts.effective_ppn_rate);
        setPphRates(opts.pph_rates);
        if (opts.ppn_types?.length) {
          setPpnTypes(opts.ppn_types);
        }
        if (!entry.pph_rate_id) {
          const def = opts.pph_rates.find((r) => r.is_default) ?? opts.pph_rates[0];
          if (def) setPphRateId((prev) => prev || def.id);
        }
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [open, divisionId, entry.ppn_rate, entry.pph_rate_id]);

  useEffect(() => {
    if (open) {
      setNominal(entry.nominal);
      setPpnType(isOffInvoice ? "" : (entry.ppn_type || "PPN_KELUARAN"));
      setPphRateId(entry.pph_rate_id || "");
      setEffectivePpnRate(entry.ppn_rate ?? 11);
      setOutletName(entry.outlet_name || "");
      setNoDokumen(entry.no_dokumen || "");
      setTglDokumen(entry.tgl_dokumen ? entry.tgl_dokumen.slice(0, 10) : "");
      setPeriodeMonth(
        entry.periode && entry.periode.length === 7 ? entry.periode : "",
      );
      setKriteria(entry.kriteria || "UMUM");
      setError(null);
    }
  }, [open, entry, isOffInvoice]);

  const selectedPphRate =
    pphRates.find((r) => r.id === pphRateId)?.rate ?? entry.pph_rate ?? 0;
  const preview = computeTaxBreakdown(
    nominal,
    isOffInvoice ? "" : (ppnType || "PPN_KELUARAN"),
    effectivePpnRate,
    selectedPphRate,
  );

  const handleSubmit = async (submitNow: boolean) => {
    if (nominal <= 0) {
      setError("Nominal harus lebih dari 0.");
      return;
    }

    setError(null);
    if (submitNow) {
      setSubmittingNow(true);
    } else {
      setSaving(true);
    }

    try {
      await updatePromoEntry(entry.id, {
        nominal,
        ppn_type: isOffInvoice ? null : (ppnType || "PPN_KELUARAN"),
        pph_rate_id: pphRateId || null,
        outlet_name: outletName.trim() || null,
        no_dokumen: noDokumen.trim() || null,
        tgl_dokumen: tglDokumen || null,
        periode_month: periodeMonth.trim() || null,
        kriteria: kriteria.trim() || "UMUM",
        submit_now: submitNow,
      });
      onSuccess();
      onClose();
    } catch (err: any) {
      const msg =
        err?.response?.data?.message ||
        err?.response?.data?.error?.message ||
        err?.message ||
        "Gagal menyimpan perubahan entri.";
      setError(msg);
    } finally {
      setSaving(false);
      setSubmittingNow(false);
    }
  };

  const isBusy = saving || submittingNow;

  return (
    <SettleModal
      open={open}
      onClose={() => {
        if (!isBusy) onClose();
      }}
      title="Perbaiki & Edit Entri Promo"
      description={`Kode: ${entry.kode_promo} · ${entry.nama_promo}`}
      size="lg"
      footer={
        <div className="flex w-full flex-wrap items-center justify-between gap-2">
          <Button
            type="button"
            variant="outline"
            onClick={onClose}
            disabled={isBusy}
          >
            Batal
          </Button>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={isBusy}
              onClick={() => handleSubmit(false)}
            >
              {saving ? (
                <>
                  <Loader2 className="mr-1.5 size-4 animate-spin" />
                  Menyimpan...
                </>
              ) : (
                "Simpan Draf"
              )}
            </Button>
            <Button
              type="button"
              variant="default"
              disabled={isBusy}
              onClick={() => handleSubmit(true)}
            >
              {submittingNow ? (
                <>
                  <Loader2 className="mr-1.5 size-4 animate-spin" />
                  Mengajukan...
                </>
              ) : (
                <>
                  <RefreshCw className="mr-1.5 size-4" />
                  Simpan & Ajukan Sekarang
                </>
              )}
            </Button>
          </div>
        </div>
      }
    >
      <form
        onSubmit={(e) => e.preventDefault()}
        onKeyDown={handleEnterKeyNavigation}
        className="space-y-4 py-1"
      >
        {error && (
          <div className="rounded-lg bg-[var(--status-rejected-tint)] p-3 text-xs text-[var(--status-rejected-text)]">
            {error}
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="text-xs font-medium text-ink-11">
              Nominal Kwitansi / Realisasi (Rp)
              <RequiredMark />
            </label>
            <input
              type="number"
              min="1"
              step="any"
              value={nominal || ""}
              onChange={(e) => setNominal(parseFloat(e.target.value) || 0)}
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
              required
            />
          </div>

          <div>
            <label className="text-xs font-medium text-ink-11">
              Jenis PPN (Tarif {effectivePpnRate}%)
            </label>
            {isOffInvoice ? (
              <div className="mt-1 rounded-lg border border-amber-300/60 bg-amber-500/10 p-2 text-xs text-amber-700 dark:text-amber-300">
                Kategori Off Invoice: dipilih Admin saat Approval.
              </div>
            ) : (
              <select
                value={ppnType || "PPN_KELUARAN"}
                onChange={(e) => setPpnType(e.target.value as PpnType)}
                className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
              >
                {ppnTypes.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            )}
          </div>

          <div>
            <label className="text-xs font-medium text-ink-11">
              Nama Outlet / Toko
            </label>
            <input
              type="text"
              value={outletName}
              onChange={(e) => setOutletName(e.target.value)}
              placeholder="cth: INDOMARET CABANG UTAMA"
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
          </div>

          <div>
            <label className="text-xs font-medium text-ink-11">
              No. Dokumen / Kwitansi / Bukti
            </label>
            <input
              type="text"
              value={noDokumen}
              onChange={(e) => setNoDokumen(e.target.value)}
              placeholder="cth: KW-2026-00123"
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
          </div>

          <div>
            <label className="text-xs font-medium text-ink-11">
              Tanggal Dokumen
            </label>
            <input
              type="date"
              value={tglDokumen}
              onChange={(e) => setTglDokumen(e.target.value)}
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
          </div>

          <div>
            <label className="text-xs font-medium text-ink-11">
              Periode Bulan (opsional, cth: 2026-05)
            </label>
            <input
              type="month"
              value={periodeMonth}
              onChange={(e) => setPeriodeMonth(e.target.value)}
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
          </div>

          <div>
            <label className="text-xs font-medium text-ink-11">
              Tarif PPh
            </label>
            <select
              value={pphRateId}
              onChange={(e) => setPphRateId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            >
              {pphRates.length === 0 && <option value="">Tanpa PPh (0%)</option>}
              {pphRates.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="text-xs font-medium text-ink-11">
              Kriteria Klaim
            </label>
            <select
              value={kriteria}
              onChange={(e) => setKriteria(e.target.value)}
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            >
              <option value="UMUM">UMUM (Standar)</option>
              <option value="EXCLUSIVE">EXCLUSIVE (Khusus Key Account)</option>
            </select>
          </div>

          <div className="sm:col-span-2 grid grid-cols-3 gap-2 rounded-lg border border-line bg-ink-2/50 p-3 text-xs">
            <div>
              <span className="text-[11px] text-ink-10">DPP</span>
              <p className="font-mono font-semibold text-ink-12">{formatRupiah(preview.dpp)}</p>
            </div>
            <div>
              <span className="text-[11px] text-ink-10">
                {ppnType === "TANPA_PPN"
                  ? "PPN (Tanpa PPN / 0%)"
                  : ppnType === "PPN_DIRECT"
                    ? "PPN Info (Claim Rp 0)"
                    : `PPN (${effectivePpnRate}%)`}
              </span>
              <p className="font-mono font-semibold text-ink-12">{formatRupiah(preview.ppnIncludedInfo)}</p>
            </div>
            <div>
              <span className="text-[11px] text-ink-10">PPh ({selectedPphRate}%)</span>
              <p className="font-mono font-semibold text-ink-12">{formatRupiah(preview.pphAmount)}</p>
            </div>
          </div>
        </div>
      </form>
    </SettleModal>
  );
}
