import { useState, useEffect } from "react";
import { Loader2, RefreshCw } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import { updatePromoEntry, type PromoEntryDetail } from "@/services/promo";
import { Button } from "@/components/ui/button";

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
  const [nominal, setNominal] = useState<number>(entry.nominal);
  const [isPpnIncluded, setIsPpnIncluded] = useState<boolean>(
    entry.is_ppn_included !== false,
  );
  const [outletName, setOutletName] = useState(entry.outlet_name || "");
  const [noDokumen, setNoDokumen] = useState(entry.no_dokumen || "");
  const [tglDokumen, setTglDokumen] = useState(entry.tgl_dokumen ? entry.tgl_dokumen.slice(0, 10) : "");
  const [periodeMonth, setPeriodeMonth] = useState(
    entry.periode && entry.periode.length === 7 ? entry.periode : "",
  );
  const [kriteria, setKriteria] = useState(entry.kriteria || "UMUM");
  const [pphRate, setPphRate] = useState<string>(
    entry.pph_rate != null ? String(entry.pph_rate) : "2",
  );
  const [pphAmount, setPphAmount] = useState<string>(
    entry.pph_amount != null ? String(entry.pph_amount) : "",
  );

  const [saving, setSaving] = useState(false);
  const [submittingNow, setSubmittingNow] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setNominal(entry.nominal);
      setIsPpnIncluded(entry.is_ppn_included !== false);
      setOutletName(entry.outlet_name || "");
      setNoDokumen(entry.no_dokumen || "");
      setTglDokumen(entry.tgl_dokumen ? entry.tgl_dokumen.slice(0, 10) : "");
      setPeriodeMonth(
        entry.periode && entry.periode.length === 7 ? entry.periode : "",
      );
      setKriteria(entry.kriteria || "UMUM");
      setPphRate(entry.pph_rate != null ? String(entry.pph_rate) : "2");
      setPphAmount(entry.pph_amount != null ? String(entry.pph_amount) : "");
      setError(null);
    }
  }, [open, entry]);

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

    const parsedPphRate = pphRate ? parseFloat(pphRate) : null;
    const parsedPphAmount = pphAmount ? parseFloat(pphAmount) : null;

    try {
      await updatePromoEntry(entry.id, {
        nominal,
        is_ppn_included: isPpnIncluded,
        outlet_name: outletName.trim() || null,
        no_dokumen: noDokumen.trim() || null,
        tgl_dokumen: tglDokumen || null,
        periode_month: periodeMonth.trim() || null,
        kriteria: kriteria.trim() || "UMUM",
        pph_rate: parsedPphRate != null && !Number.isNaN(parsedPphRate) ? parsedPphRate : null,
        pph_amount: parsedPphAmount != null && !Number.isNaN(parsedPphAmount) ? parsedPphAmount : null,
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
      <div className="space-y-4 py-1">
        {error && (
          <div className="rounded-lg bg-[var(--status-rejected-tint)] p-3 text-xs text-[var(--status-rejected-text)]">
            {error}
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="text-xs font-medium text-ink-11">
              Nominal Kwitansi / Realisasi (Rp) *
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
              Perlakuan PPN
            </label>
            <div className="mt-2.5 flex items-center gap-2">
              <input
                id="edit-is-ppn"
                type="checkbox"
                checked={isPpnIncluded}
                onChange={(e) => setIsPpnIncluded(e.target.checked)}
                className="size-4 rounded border-line text-primary focus:ring-primary"
              />
              <label
                htmlFor="edit-is-ppn"
                className="cursor-pointer text-xs text-ink-12"
              >
                Nominal sudah termasuk PPN (Include PPN)
              </label>
            </div>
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
              Tarif PPh (%)
            </label>
            <input
              type="number"
              min="0"
              max="100"
              step="any"
              value={pphRate}
              onChange={(e) => setPphRate(e.target.value)}
              placeholder="2"
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
          </div>

          <div>
            <label className="text-xs font-medium text-ink-11">
              Nominal PPh (Rp)
            </label>
            <input
              type="number"
              min="0"
              step="any"
              value={pphAmount}
              onChange={(e) => setPphAmount(e.target.value)}
              placeholder="0"
              className="mt-1 w-full rounded-lg border border-line bg-panel p-2 text-sm text-ink-12 outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
          </div>

          <div className="sm:col-span-2">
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
        </div>
      </div>
    </SettleModal>
  );
}
