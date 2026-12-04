import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Check, FileText, Loader2 } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { updateRealisasiNd, type UpdateRealisasiNdPayload } from "@/services/realisasi";
import { formatRupiah } from "@/lib/promo";
import { getApiErrorMessage } from "@/lib/errors";
import type { Realisasi } from "@/types/finance";

interface RealisasiNdModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  realisasi: Realisasi;
}

interface BarisNdDraft {
  id: string;
  no_invoice: string | null;
  outlet_name: string | null;
  nilai_realisasi: number;
  no_nd: string;
  nilai_pembanding: string;
  nilai_adjustment: string;
}

export function RealisasiNdModal({
  isOpen,
  onClose,
  onSuccess,
  realisasi,
}: RealisasiNdModalProps) {
  const hasBaris = Boolean(realisasi.baris && realisasi.baris.length > 0);

  const [headerNoNd, setHeaderNoNd] = useState("");
  const [headerTotalPembanding, setHeaderTotalPembanding] = useState("");
  const [barisDrafts, setBarisDrafts] = useState<BarisNdDraft[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setHeaderNoNd(realisasi.header_no_nd ?? realisasi.no_nd ?? "");
    setHeaderTotalPembanding(
      realisasi.header_total_pembanding !== null && realisasi.header_total_pembanding !== undefined
        ? String(realisasi.header_total_pembanding)
        : realisasi.has_pembanding && !hasBaris
        ? String(realisasi.total_pembanding)
        : ""
    );
    setBarisDrafts(
      (realisasi.baris || []).map((b) => ({
        id: b.id,
        no_invoice: b.no_invoice,
        outlet_name: b.outlet_name,
        nilai_realisasi: Number(b.nilai_realisasi) || 0,
        no_nd: b.no_nd ?? "",
        nilai_pembanding:
          b.nilai_pembanding !== null && b.nilai_pembanding !== undefined
            ? String(b.nilai_pembanding)
            : "",
        nilai_adjustment:
          b.nilai_adjustment !== null && b.nilai_adjustment !== undefined
            ? String(b.nilai_adjustment)
            : "",
      }))
    );
    setErrorMsg(null);
  }, [isOpen, realisasi, hasBaris]);

  const handleBarisChange = (
    idx: number,
    field: "no_nd" | "nilai_pembanding" | "nilai_adjustment",
    val: string
  ) => {
    setBarisDrafts((prev) => {
      const next = [...prev];
      next[idx] = { ...next[idx], [field]: val };
      return next;
    });
  };

  const handleApplyHeaderNdToAll = () => {
    const trimmed = headerNoNd.trim();
    if (!trimmed) return;
    setBarisDrafts((prev) => prev.map((row) => ({ ...row, no_nd: trimmed })));
  };

  const previewSummary = useMemo(() => {
    if (!hasBaris) {
      const hasVal = headerTotalPembanding.trim() !== "";
      const comp = hasVal ? Number(headerTotalPembanding) : 0;
      const validComp = hasVal && !Number.isNaN(comp) ? comp : 0;
      return {
        hasPembanding: hasVal && !Number.isNaN(comp),
        totalRealisasi: Number(realisasi.total_bruto) || 0,
        totalPembanding: validComp,
        selisih: hasVal && !Number.isNaN(comp) ? (Number(realisasi.total_bruto) || 0) - validComp : 0,
      };
    }

    let totalComp = 0;
    let totalSelisih = 0;
    let anyComp = false;
    for (const row of barisDrafts) {
      if (row.nilai_pembanding.trim() !== "") {
        const comp = Number(row.nilai_pembanding);
        if (!Number.isNaN(comp)) {
          anyComp = true;
          totalComp += comp;
          totalSelisih += row.nilai_realisasi - comp;
        }
      }
    }
    return {
      hasPembanding: anyComp,
      totalRealisasi: Number(realisasi.total_bruto) || 0,
      totalPembanding: totalComp,
      selisih: totalSelisih,
    };
  }, [hasBaris, headerTotalPembanding, barisDrafts, realisasi.total_bruto]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    const payload: UpdateRealisasiNdPayload = {
      no_nd: headerNoNd.trim() || null,
    };

    if (!hasBaris) {
      if (headerTotalPembanding.trim() !== "") {
        const num = Number(headerTotalPembanding);
        if (Number.isNaN(num) || num < 0) {
          setErrorMsg("Nominal pembanding ND tidak valid atau bernilai negatif.");
          return;
        }
        payload.total_pembanding = num;
      } else {
        payload.total_pembanding = null;
      }
    } else {
      const barisPayload = [];
      for (let i = 0; i < barisDrafts.length; i++) {
        const row = barisDrafts[i];
        let nilaiPemb: number | null = null;
        if (row.nilai_pembanding.trim() !== "") {
          nilaiPemb = Number(row.nilai_pembanding);
          if (Number.isNaN(nilaiPemb) || nilaiPemb < 0) {
            setErrorMsg(`Nilai pembanding pada baris ke-${i + 1} tidak valid atau negatif.`);
            return;
          }
        }
        let nilaiAdj: number | null = null;
        if (row.nilai_adjustment.trim() !== "") {
          nilaiAdj = Number(row.nilai_adjustment);
          if (Number.isNaN(nilaiAdj)) {
            setErrorMsg(`Nilai adjustment pada baris ke-${i + 1} tidak valid.`);
            return;
          }
        }
        barisPayload.push({
          id: row.id,
          no_nd: row.no_nd.trim() || null,
          nilai_pembanding: nilaiPemb,
          nilai_adjustment: nilaiAdj,
        });
      }
      payload.baris = barisPayload;
    }

    setIsSubmitting(true);
    try {
      await updateRealisasiNd(realisasi.id, payload);
      onSuccess();
      onClose();
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err, "Gagal menyimpan data ND & pembanding."));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <SettleModal
      open={isOpen}
      onClose={onClose}
      size="xl"
      title="Input / Edit Nomor ND & Pembanding"
      description="Catat nomor ND dan nominal pembanding dari principal untuk melihat selisih realisasi secara langsung."
      footer={
        <div className="flex items-center justify-end gap-2">
          <Button variant="outline" size="sm" onClick={onClose} disabled={isSubmitting}>
            Batal
          </Button>
          <Button
            variant="default"
            size="sm"
            onClick={handleSubmit}
            disabled={isSubmitting}
            className="flex items-center gap-2"
          >
            {isSubmitting ? <Loader2 className="size-4 animate-spin" /> : <Check className="size-4" />}
            <span>Simpan Data ND</span>
          </Button>
        </div>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {errorMsg && (
          <div className="flex items-center gap-2 rounded-xl bg-danger-50 p-3 text-xs text-danger-700 dark:bg-danger-950/30 dark:text-danger-300">
            <AlertCircle className="size-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {/* Header ND section */}
        <div className="grid grid-cols-1 gap-3 rounded-xl border border-neutral-200/80 bg-neutral-50/70 p-4 sm:grid-cols-2 dark:border-neutral-800 dark:bg-neutral-800/40">
          <div>
            <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
              Nomor ND Utama / Referensi
            </label>
            <div className="flex items-center gap-2">
              <div className="relative flex-1">
                <FileText className="absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-neutral-400" />
                <Input
                  type="text"
                  value={headerNoNd}
                  onChange={(e) => setHeaderNoNd(e.target.value)}
                  placeholder="Mis. ND-FFI-2026-07-001"
                  className="pl-8 font-mono text-xs"
                />
              </div>
              {hasBaris && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={handleApplyHeaderNdToAll}
                  disabled={!headerNoNd.trim()}
                  className="h-9 shrink-0 px-2.5 text-[11px]"
                >
                  Terapkan ke Semua
                </Button>
              )}
            </div>
          </div>

          {!hasBaris ? (
            <div>
              <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Nominal Pembanding ND (Rp)
              </label>
              <Input
                type="number"
                min="0"
                step="0.01"
                value={headerTotalPembanding}
                onChange={(e) => setHeaderTotalPembanding(e.target.value)}
                placeholder="Masukkan nominal sesuai ND..."
                className="font-mono text-xs"
              />
            </div>
          ) : (
            <div className="flex flex-col justify-center text-xs text-neutral-500 dark:text-neutral-400">
              <span className="font-medium text-neutral-700 dark:text-neutral-300">
                Mode Rincian Per Baris ({barisDrafts.length} kwitansi)
              </span>
              <span className="text-[11px]">
                Isi nomor ND dan nilai pembanding masing-masing baris di bawah. Total pembanding header dihitung otomatis.
              </span>
            </div>
          )}
        </div>

        {/* Baris table when hasBaris */}
        {hasBaris && (
          <div className="max-h-[340px] overflow-auto rounded-xl border border-neutral-200 dark:border-neutral-800">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-neutral-100 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
                <tr>
                  <th className="p-2.5">Invoice / Outlet</th>
                  <th className="p-2.5 text-right">Realisasi</th>
                  <th className="p-2.5">Nomor ND</th>
                  <th className="p-2.5">Pembanding ND (Rp)</th>
                  <th className="p-2.5">Adjustment (Rp)</th>
                  <th className="p-2.5 text-right">Selisih</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100 dark:divide-neutral-800">
                {barisDrafts.map((row, idx) => {
                  const hasComp = row.nilai_pembanding.trim() !== "";
                  const compNum = hasComp ? Number(row.nilai_pembanding) : 0;
                  const validComp = hasComp && !Number.isNaN(compNum);
                  const diff = validComp ? row.nilai_realisasi - compNum : null;

                  return (
                    <tr key={row.id} className="bg-white dark:bg-neutral-900">
                      <td className="p-2.5 align-middle">
                        <div className="font-mono font-semibold text-neutral-900 dark:text-neutral-100">
                          {row.no_invoice || "-"}
                        </div>
                        <div className="max-w-[160px] truncate text-[11px] text-neutral-500">
                          {row.outlet_name || "Tanpa Nama Outlet"}
                        </div>
                      </td>
                      <td className="p-2.5 text-right align-middle font-mono font-semibold text-neutral-900 dark:text-neutral-100">
                        {formatRupiah(row.nilai_realisasi)}
                      </td>
                      <td className="p-2.5 align-middle">
                        <Input
                          type="text"
                          value={row.no_nd}
                          onChange={(e) => handleBarisChange(idx, "no_nd", e.target.value)}
                          placeholder="No. ND..."
                          className="h-8 min-w-[125px] font-mono text-xs"
                        />
                      </td>
                      <td className="p-2.5 align-middle">
                        <Input
                          type="number"
                          min="0"
                          step="0.01"
                          value={row.nilai_pembanding}
                          onChange={(e) =>
                            handleBarisChange(idx, "nilai_pembanding", e.target.value)
                          }
                          placeholder="0"
                          className="h-8 min-w-[120px] text-right font-mono text-xs"
                        />
                      </td>
                      <td className="p-2.5 align-middle">
                        <Input
                          type="number"
                          step="0.01"
                          value={row.nilai_adjustment}
                          onChange={(e) =>
                            handleBarisChange(idx, "nilai_adjustment", e.target.value)
                          }
                          placeholder="Opsional"
                          className="h-8 min-w-[100px] text-right font-mono text-xs"
                        />
                      </td>
                      <td className="p-2.5 text-right align-middle font-mono font-semibold">
                        {diff === null ? (
                          <span className="text-neutral-400">-</span>
                        ) : (
                          <span
                            className={
                              diff === 0
                                ? "text-success-600 dark:text-success-400"
                                : "text-amber-600 dark:text-amber-400"
                            }
                          >
                            {formatRupiah(diff)}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Live Summary */}
        <div className="grid grid-cols-3 gap-2 rounded-xl border border-neutral-200 bg-neutral-50/70 p-3 text-center dark:border-neutral-800 dark:bg-neutral-800/40">
          <div className="rounded-lg bg-white p-2 shadow-xs dark:bg-neutral-900">
            <div className="text-[10px] text-neutral-500">Total Realisasi</div>
            <div className="truncate font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {formatRupiah(previewSummary.totalRealisasi)}
            </div>
          </div>
          <div className="rounded-lg bg-white p-2 shadow-xs dark:bg-neutral-900">
            <div className="text-[10px] text-neutral-500">Total Pembanding ND</div>
            <div className="truncate font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {previewSummary.hasPembanding ? formatRupiah(previewSummary.totalPembanding) : "-"}
            </div>
          </div>
          <div className="rounded-lg bg-white p-2 shadow-xs dark:bg-neutral-900">
            <div className="text-[10px] text-neutral-500">Selisih</div>
            <div
              className={`truncate font-mono text-xs font-bold ${
                !previewSummary.hasPembanding
                  ? "text-neutral-400"
                  : previewSummary.selisih === 0
                  ? "text-success-600 dark:text-success-400"
                  : "text-amber-600 dark:text-amber-400"
              }`}
            >
              {previewSummary.hasPembanding ? formatRupiah(previewSummary.selisih) : "-"}
            </div>
          </div>
        </div>
      </form>
    </SettleModal>
  );
}
