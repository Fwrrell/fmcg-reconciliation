import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Check, FileText, Loader2, Plus, Trash2 } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Button } from "@/components/ui/button";
import { Input, RequiredMark } from "@/components/ui/form";
import { handleEnterKeyNavigation } from "@/lib/form-navigation";
import {
  updateRealisasiNd,
  type UpdateRealisasiNdItemInput,
  type UpdateRealisasiNdPayload,
} from "@/services/realisasi";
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

interface MultiNdDraft {
  no_nd: string;
  nilai_pembanding: string;
  nomor_faktur: string;
  tanggal_pelunasan_nd: string;
  rupiah_pelunasan_nd: string;
  catatan: string;
}

type NdMode = "multi" | "baris";

function roundMoney(value: number) {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

export function RealisasiNdModal({
  isOpen,
  onClose,
  onSuccess,
  realisasi,
}: RealisasiNdModalProps) {
  const hasBaris = Boolean(realisasi.baris && realisasi.baris.length > 0);

  const [mode, setMode] = useState<NdMode>("multi");
  const [headerNoNd, setHeaderNoNd] = useState("");
  const [barisDrafts, setBarisDrafts] = useState<BarisNdDraft[]>([]);
  const [multiDrafts, setMultiDrafts] = useState<MultiNdDraft[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    const hasBarisComp = (realisasi.baris || []).some(
      (b) => b.nilai_pembanding !== null && b.nilai_pembanding !== undefined
    );
    const hasMultiNd = (realisasi.nd_items || []).length > 0;
    setMode(hasBaris ? (hasMultiNd && !hasBarisComp ? "multi" : "baris") : "multi");
    setHeaderNoNd(realisasi.header_no_nd ?? realisasi.no_nd ?? "");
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
    const existingNd = realisasi.nd_items || [];
    if (existingNd.length > 0) {
      setMultiDrafts(
        existingNd.map((item) => ({
          no_nd: item.no_nd,
          nilai_pembanding:
            item.nilai_pembanding !== null && item.nilai_pembanding !== undefined
              ? String(item.nilai_pembanding)
              : "",
          nomor_faktur: item.nomor_faktur ?? "",
          tanggal_pelunasan_nd: item.tanggal_pelunasan_nd ?? "",
          rupiah_pelunasan_nd:
            item.rupiah_pelunasan_nd !== null && item.rupiah_pelunasan_nd !== undefined
              ? String(item.rupiah_pelunasan_nd)
              : "",
          catatan: item.catatan ?? "",
        }))
      );
    } else {
      const fallbackPembanding =
        realisasi.header_total_pembanding !== null &&
        realisasi.header_total_pembanding !== undefined
          ? String(realisasi.header_total_pembanding)
          : !hasBaris && realisasi.has_pembanding
          ? String(realisasi.total_pembanding)
          : "";
      setMultiDrafts([
        {
          no_nd: realisasi.header_no_nd ?? realisasi.no_nd ?? "",
          nilai_pembanding: fallbackPembanding,
          nomor_faktur: "",
          tanggal_pelunasan_nd: "",
          rupiah_pelunasan_nd: "",
          catatan: "",
        },
      ]);
    }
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

  const handleMultiChange = (
    idx: number,
    field:
      | "no_nd"
      | "nilai_pembanding"
      | "nomor_faktur"
      | "tanggal_pelunasan_nd"
      | "rupiah_pelunasan_nd"
      | "catatan",
    val: string
  ) => {
    setMultiDrafts((prev) => {
      const next = [...prev];
      next[idx] = { ...next[idx], [field]: val };
      return next;
    });
  };

  const handleAddMultiNd = () => {
    setMultiDrafts((prev) => [
      ...prev,
      {
        no_nd: "",
        nilai_pembanding: "",
        nomor_faktur: "",
        tanggal_pelunasan_nd: "",
        rupiah_pelunasan_nd: "",
        catatan: "",
      },
    ]);
  };

  const handleRemoveMultiNd = (idx: number) => {
    setMultiDrafts((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleApplyHeaderNdToAll = () => {
    const trimmed = headerNoNd.trim();
    if (!trimmed) return;
    setBarisDrafts((prev) => prev.map((row) => ({ ...row, no_nd: trimmed })));
  };

  const previewSummary = useMemo(() => {
    const totalRealisasi = roundMoney(Number(realisasi.total_bruto) || 0);
    if (mode === "multi") {
      let totalComp = 0;
      let anyComp = false;
      let totalPelunasan = 0;
      let anyPelunasan = false;
      for (const row of multiDrafts) {
        if (row.nilai_pembanding.trim() !== "") {
          const comp = Number(row.nilai_pembanding);
          if (Number.isFinite(comp) && comp >= 0) {
            anyComp = true;
            totalComp += comp;
          }
        }
        if (row.rupiah_pelunasan_nd.trim() !== "") {
          const pel = Number(row.rupiah_pelunasan_nd);
          if (Number.isFinite(pel) && pel >= 0) {
            anyPelunasan = true;
            totalPelunasan += pel;
          }
        }
      }
      const roundedComp = roundMoney(totalComp);
      return {
        hasPembanding: anyComp,
        hasPelunasan: anyPelunasan,
        totalRealisasi,
        totalPembanding: roundedComp,
        totalPelunasanNd: roundMoney(totalPelunasan),
        selisih: anyComp ? roundMoney(totalRealisasi - roundedComp) : 0,
      };
    }

    let totalComp = 0;
    let totalSelisih = 0;
    let anyComp = false;
    for (const row of barisDrafts) {
      if (row.nilai_pembanding.trim() !== "") {
        const comp = Number(row.nilai_pembanding);
        if (Number.isFinite(comp) && comp >= 0) {
          anyComp = true;
          totalComp += comp;
          totalSelisih += row.nilai_realisasi - comp;
        }
      }
    }
    return {
      hasPembanding: anyComp,
      hasPelunasan: false,
      totalRealisasi,
      totalPembanding: roundMoney(totalComp),
      totalPelunasanNd: 0,
      selisih: roundMoney(totalSelisih),
    };
  }, [mode, multiDrafts, barisDrafts, realisasi.total_bruto]);

  const handleSubmit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setErrorMsg(null);

    if (mode === "multi") {
      const ndPayload: UpdateRealisasiNdItemInput[] = [];
      const seenNoNd = new Set<string>();
      for (let i = 0; i < multiDrafts.length; i++) {
        const row = multiDrafts[i];
        const noNd = row.no_nd.trim();
        if (!noNd) {
          setErrorMsg(`Nomor ND pada baris ke-${i + 1} wajib diisi.`);
          return;
        }
        if (noNd.length > 100) {
          setErrorMsg(`Nomor ND pada baris ke-${i + 1} melebihi 100 karakter.`);
          return;
        }
        const key = noNd.toLocaleLowerCase("id-ID");
        if (seenNoNd.has(key)) {
          setErrorMsg(`Nomor ND duplikat: ${noNd}.`);
          return;
        }
        seenNoNd.add(key);

        let nilaiPembanding: number | null = null;
        if (row.nilai_pembanding.trim() !== "") {
          const parsed = Number(row.nilai_pembanding);
          if (!Number.isFinite(parsed) || parsed < 0) {
            setErrorMsg(
              `Nilai pembanding pada baris ke-${i + 1} tidak valid atau bernilai negatif.`
            );
            return;
          }
          nilaiPembanding = roundMoney(parsed);
        }

        const nomorFaktur = row.nomor_faktur.trim();
        if (nomorFaktur.length > 100) {
          setErrorMsg(`Nomor Faktur pada baris ke-${i + 1} melebihi 100 karakter.`);
          return;
        }

        let rupiahPelunasanNd: number | null = null;
        if (row.rupiah_pelunasan_nd.trim() !== "") {
          const parsedPelunasan = Number(row.rupiah_pelunasan_nd);
          if (!Number.isFinite(parsedPelunasan) || parsedPelunasan < 0) {
            setErrorMsg(
              `Rupiah Pelunasan ND pada baris ke-${i + 1} tidak valid atau bernilai negatif.`
            );
            return;
          }
          rupiahPelunasanNd = roundMoney(parsedPelunasan);
        }

        ndPayload.push({
          no_nd: noNd,
          nilai_pembanding: nilaiPembanding,
          nomor_faktur: nomorFaktur || null,
          tanggal_pelunasan_nd: row.tanggal_pelunasan_nd.trim() || null,
          rupiah_pelunasan_nd: rupiahPelunasanNd,
          catatan: row.catatan.trim() || null,
        });
      }

      const payload: UpdateRealisasiNdPayload = { nd_items: ndPayload };
      if (hasBaris) {
        payload.clear_baris_pembanding = true;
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
      return;
    }

    const payload: UpdateRealisasiNdPayload = {
      no_nd: headerNoNd.trim() || null,
    };
    const barisPayload = [];
    for (let i = 0; i < barisDrafts.length; i++) {
      const row = barisDrafts[i];
      let nilaiPemb: number | null = null;
      if (row.nilai_pembanding.trim() !== "") {
        nilaiPemb = Number(row.nilai_pembanding);
        if (!Number.isFinite(nilaiPemb) || nilaiPemb < 0) {
          setErrorMsg(`Nilai pembanding pada baris ke-${i + 1} tidak valid atau negatif.`);
          return;
        }
        nilaiPemb = roundMoney(nilaiPemb);
      }
      let nilaiAdj: number | null = null;
      if (row.nilai_adjustment.trim() !== "") {
        nilaiAdj = Number(row.nilai_adjustment);
        if (!Number.isFinite(nilaiAdj)) {
          setErrorMsg(`Nilai adjustment pada baris ke-${i + 1} tidak valid.`);
          return;
        }
        nilaiAdj = roundMoney(nilaiAdj);
      }
      barisPayload.push({
        id: row.id,
        no_nd: row.no_nd.trim() || null,
        nilai_pembanding: nilaiPemb,
        nilai_adjustment: nilaiAdj,
      });
    }
    payload.baris = barisPayload;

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
      description="Catat satu atau lebih nomor ND beserta nilai pembanding dari principal untuk melihat selisih realisasi secara langsung."
      footer={
        <div className="flex items-center justify-end gap-2">
          <Button variant="outline" size="sm" onClick={onClose} disabled={isSubmitting}>
            Batal
          </Button>
          <Button
            variant="default"
            size="sm"
            onClick={() => void handleSubmit()}
            disabled={isSubmitting}
            className="flex items-center gap-2 whitespace-nowrap"
          >
            {isSubmitting ? <Loader2 className="size-4 animate-spin" /> : <Check className="size-4" />}
            <span>Simpan Data ND</span>
          </Button>
        </div>
      }
    >
      <form
        onSubmit={handleSubmit}
        onKeyDown={handleEnterKeyNavigation}
        className="space-y-4"
      >
        {errorMsg && (
          <div className="flex items-center gap-2 rounded-xl bg-danger-50 p-3 text-xs text-danger-700 dark:bg-danger-950/30 dark:text-danger-300">
            <AlertCircle className="size-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {hasBaris && (
          <div className="inline-flex rounded-xl border border-neutral-200 bg-neutral-100 p-1 dark:border-neutral-800 dark:bg-neutral-800/60">
            <Button
              type="button"
              size="sm"
              variant={mode === "multi" ? "default" : "ghost"}
              onClick={() => setMode("multi")}
              className="h-8 text-xs whitespace-nowrap"
            >
              Multi Nomor ND
            </Button>
            <Button
              type="button"
              size="sm"
              variant={mode === "baris" ? "default" : "ghost"}
              onClick={() => setMode("baris")}
              className="h-8 text-xs whitespace-nowrap"
            >
              Per Baris Kwitansi
            </Button>
          </div>
        )}

        {mode === "multi" ? (
          <div className="rounded-xl border border-neutral-200/80 bg-neutral-50/70 p-4 dark:border-neutral-800 dark:bg-neutral-800/40">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-2 text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                  <FileText className="size-4" />
                  <span>Daftar Nomor ND ({multiDrafts.length})</span>
                </div>
                <p className="mt-1 text-[11px] text-neutral-500 dark:text-neutral-400">
                  Tambahkan semua nomor ND dan nominal pembandingnya. Nomor ND pertama menjadi nomor ND utama.
                </p>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleAddMultiNd}
                className="h-8 gap-1.5 px-2.5 text-xs whitespace-nowrap"
              >
                <Plus className="size-3.5" />
                <span>Tambah Nomor ND</span>
              </Button>
            </div>

            {multiDrafts.length === 0 ? (
              <div className="mt-3 rounded-lg border border-dashed border-neutral-300 p-6 text-center text-xs text-neutral-500 dark:border-neutral-700">
                Belum ada nomor ND. Klik &quot;Tambah Nomor ND&quot; untuk mulai mengisi.
              </div>
            ) : (
              <div className="mt-3 max-h-[320px] overflow-auto rounded-lg border border-neutral-200 bg-white dark:border-neutral-800 dark:bg-neutral-900">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-neutral-100 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
                    <tr>
                      <th className="w-10 p-2.5">#</th>
                      <th className="p-2.5">
                        Nomor ND
                        <RequiredMark />
                      </th>
                      <th className="p-2.5 text-right">Pembanding ND (Rp)</th>
                      <th className="p-2.5">Nomor Faktur</th>
                      <th className="p-2.5">Tgl Pelunasan ND</th>
                      <th className="p-2.5 text-right">Rupiah Pelunasan ND (Rp)</th>
                      <th className="p-2.5">Catatan</th>
                      <th className="w-12 p-2.5 text-center">Aksi</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-neutral-100 dark:divide-neutral-800">
                    {multiDrafts.map((row, idx) => (
                      <tr key={idx} className="bg-white dark:bg-neutral-900">
                        <td className="p-2.5 text-neutral-500">{idx + 1}</td>
                        <td className="p-2.5">
                          <Input
                            type="text"
                            value={row.no_nd}
                            onChange={(e) => handleMultiChange(idx, "no_nd", e.target.value)}
                            placeholder="Mis. ND-FFI-2026-07-001"
                            className="h-8 min-w-[160px] font-mono text-xs"
                          />
                        </td>
                        <td className="p-2.5">
                          <Input
                            type="number"
                            min="0"
                            step="any"
                            value={row.nilai_pembanding}
                            onChange={(e) =>
                              handleMultiChange(idx, "nilai_pembanding", e.target.value)
                            }
                            placeholder="0"
                            className="h-8 min-w-[130px] text-right font-mono text-xs"
                          />
                        </td>
                        <td className="p-2.5">
                          <Input
                            type="text"
                            value={row.nomor_faktur}
                            onChange={(e) => handleMultiChange(idx, "nomor_faktur", e.target.value)}
                            placeholder="Opsional"
                            className="h-8 min-w-[140px] font-mono text-xs"
                          />
                        </td>
                        <td className="p-2.5">
                          <Input
                            type="date"
                            value={row.tanggal_pelunasan_nd}
                            onChange={(e) =>
                              handleMultiChange(idx, "tanggal_pelunasan_nd", e.target.value)
                            }
                            className="h-8 min-w-[135px] text-xs"
                          />
                        </td>
                        <td className="p-2.5">
                          <Input
                            type="number"
                            min="0"
                            step="any"
                            value={row.rupiah_pelunasan_nd}
                            onChange={(e) =>
                              handleMultiChange(idx, "rupiah_pelunasan_nd", e.target.value)
                            }
                            placeholder="0"
                            className="h-8 min-w-[135px] text-right font-mono text-xs"
                          />
                        </td>
                        <td className="p-2.5">
                          <Input
                            type="text"
                            value={row.catatan}
                            onChange={(e) => handleMultiChange(idx, "catatan", e.target.value)}
                            placeholder="Opsional"
                            className="h-8 min-w-[130px] text-xs"
                          />
                        </td>
                        <td className="p-2.5 text-center">
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            onClick={() => handleRemoveMultiNd(idx)}
                            aria-label={`Hapus Nomor ND baris ${idx + 1}`}
                            className="h-8 w-8 p-0 text-danger-600 hover:bg-danger-50 dark:text-danger-400 dark:hover:bg-danger-950/40"
                          >
                            <Trash2 className="size-4" />
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        ) : (
          <>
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
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={handleApplyHeaderNdToAll}
                    disabled={!headerNoNd.trim()}
                    className="h-9 shrink-0 px-2.5 text-[11px] whitespace-nowrap"
                  >
                    Terapkan ke Semua
                  </Button>
                </div>
              </div>
              <div className="flex flex-col justify-center text-xs text-neutral-500 dark:text-neutral-400">
                <span className="font-medium text-neutral-700 dark:text-neutral-300">
                  Mode Rincian Per Baris ({barisDrafts.length} kwitansi)
                </span>
                <span className="text-[11px]">
                  Isi nomor ND dan nilai pembanding masing-masing baris di bawah. Total pembanding header dihitung otomatis.
                </span>
              </div>
            </div>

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
                    const validComp = hasComp && Number.isFinite(compNum);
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
                            step="any"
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
                            step="any"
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
          </>
        )}

        <div className="grid grid-cols-2 gap-2 rounded-xl border border-neutral-200 bg-neutral-50/70 p-3 text-center sm:grid-cols-4 dark:border-neutral-800 dark:bg-neutral-800/40">
          <div className="rounded-lg bg-white p-2 dark:bg-neutral-900">
            <div className="text-[10px] text-neutral-500">Total Realisasi</div>
            <div className="truncate font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {formatRupiah(previewSummary.totalRealisasi)}
            </div>
          </div>
          <div className="rounded-lg bg-white p-2 dark:bg-neutral-900">
            <div className="text-[10px] text-neutral-500">Total Pembanding ND</div>
            <div className="truncate font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {previewSummary.hasPembanding ? formatRupiah(previewSummary.totalPembanding) : "-"}
            </div>
          </div>
          <div className="rounded-lg bg-white p-2 dark:bg-neutral-900">
            <div className="text-[10px] text-neutral-500">Total Pelunasan ND</div>
            <div className="truncate font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {previewSummary.hasPelunasan ? formatRupiah(previewSummary.totalPelunasanNd) : "-"}
            </div>
          </div>
          <div className="rounded-lg bg-white p-2 dark:bg-neutral-900">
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
