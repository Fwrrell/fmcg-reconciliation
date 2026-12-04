import { useState, useEffect, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus, Trash2, AlertCircle, Loader2 } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { SearchableSelect } from "@/components/ui/searchable-select";
import {
  createManualRealisasi,
  updateRealisasi,
  type RealisasiProgramInput,
} from "@/services/realisasi";
import { listPromoEntries, searchMasterPromos } from "@/services/promo";
import { formatRupiah } from "@/lib/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { getApiErrorMessage } from "@/lib/errors";
import type { Realisasi } from "@/types/finance";

interface RealisasiCreateModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  initial?: Realisasi;
}

interface LinkedEntriLine {
  promo_entri_id: string;
  promo_id: string;
  kode_promo: string;
  outlet_name: string | null;
  no_dokumen: string | null;
  remaining: number;
  nominal: number;
}

const KATEGORI_OPTIONS = [
  { value: "KWITANSI", label: "Kwitansi" },
  { value: "DISKON_PRINCIPAL", label: "Diskon Principal" },
  { value: "DISKON_DISTRIBUTOR", label: "Diskon Distributor" },
  { value: "BARANG", label: "Barang" },
  { value: "KAS", label: "Kas" },
  { value: "LAINNYA", label: "Lainnya" },
];

export function RealisasiCreateModal({
  isOpen,
  onClose,
  onSuccess,
  initial,
}: RealisasiCreateModalProps) {
  const activeDivisionId = useAuthStore((s) => s.activeDivisionId) ?? "";

  const [periodeMonth, setPeriodeMonth] = useState(
    new Date().toISOString().slice(0, 7)
  );
  const [tglInput, setTglInput] = useState(
    new Date().toISOString().slice(0, 10)
  );
  const [kategori, setKategori] = useState("KWITANSI");
  const [catatan, setCatatan] = useState("");
  const [noNd, setNoNd] = useState("");
  const [totalPembanding, setTotalPembanding] = useState("");
  const [ppnRate, setPpnRate] = useState(11);
  const [pphAmountInput, setPphAmountInput] = useState("");
  const [isPpnIncluded, setIsPpnIncluded] = useState(true);
  const [programs, setPrograms] = useState<{ promo_id: string; nominal: number }[]>([
    { promo_id: "", nominal: 0 },
  ]);
  const [linkedEntries, setLinkedEntries] = useState<LinkedEntriLine[]>([]);
  const [pickedEntriId, setPickedEntriId] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: promos } = useQuery({
    queryKey: ["promo-options", activeDivisionId, "realisasi"],
    queryFn: () =>
      searchMasterPromos(activeDivisionId, "", {
        for_assign: true,
        assign_context: "realisasi",
        size: 100,
      }),
    enabled: Boolean(activeDivisionId) && isOpen,
  });

  const { data: assignableEntri } = useQuery({
    queryKey: ["entri-for-assign", activeDivisionId],
    queryFn: () =>
      listPromoEntries({
        divisionId: activeDivisionId,
        forAssign: true,
        size: 100,
      }),
    enabled: Boolean(activeDivisionId) && isOpen && !initial,
  });

  const promoOptions = useMemo(() => {
    const list = promos ? [...promos] : [];
    const seen = new Set(list.map((item) => item.id));
    if (initial?.programs) {
      for (const ip of initial.programs) {
        if (ip.promo_id && !seen.has(ip.promo_id)) {
          seen.add(ip.promo_id);
          list.push({
            id: ip.promo_id,
            kode_promo: ip.kode_promo || ip.promo_id.slice(0, 8),
            nama_promo: ip.nama_promo || "-",
            jenis_promo: "OFF_INVOICE",
            periode_type: "MONTH",
            budget_dpp: null,
            budget_gross: null,
            budget_remaining: null,
          });
        }
      }
    }
    return list;
  }, [promos, initial]);

  useEffect(() => {
    if (isOpen) {
      if (initial) {
        setPeriodeMonth(initial.periode_month || new Date().toISOString().slice(0, 7));
        setTglInput(initial.tgl_input || new Date().toISOString().slice(0, 10));
        setKategori(initial.kategori || "KWITANSI");
        setCatatan(initial.catatan || "");
        setNoNd(initial.header_no_nd ?? initial.no_nd ?? "");
        setTotalPembanding(
          initial.header_total_pembanding !== null && initial.header_total_pembanding !== undefined
            ? String(initial.header_total_pembanding)
            : initial.has_pembanding && !initial.has_baris
            ? String(initial.total_pembanding)
            : ""
        );
        setPpnRate(initial.ppn_rate !== undefined && initial.ppn_rate !== null ? Number(initial.ppn_rate) : 11);
        setPphAmountInput(
          initial.pph_amount !== undefined && initial.pph_amount !== null
            ? String(initial.pph_amount)
            : ""
        );
        setIsPpnIncluded(initial.is_ppn_included ?? true);
        if (initial.programs && initial.programs.length > 0) {
          setPrograms(
            initial.programs.map((p) => ({
              promo_id: p.promo_id,
              nominal: Number(p.nominal) || 0,
            }))
          );
        } else if (initial.promo_id) {
          setPrograms([{ promo_id: initial.promo_id, nominal: Number(initial.total_bruto) || 0 }]);
        } else {
          setPrograms([{ promo_id: "", nominal: 0 }]);
        }
      } else {
        setPeriodeMonth(new Date().toISOString().slice(0, 7));
        setTglInput(new Date().toISOString().slice(0, 10));
        setKategori("KWITANSI");
        setCatatan("");
        setNoNd("");
        setTotalPembanding("");
        setPpnRate(11);
        setPphAmountInput("");
        setIsPpnIncluded(true);
        setPrograms([{ promo_id: "", nominal: 0 }]);
      }
      setLinkedEntries([]);
      setPickedEntriId("");
      setErrorMsg(null);
    }
  }, [isOpen, initial]);

  const totalBruto = useMemo(() => {
    return programs.reduce((sum, p) => sum + (Number(p.nominal) || 0), 0);
  }, [programs]);

  const parsedPphAmount = pphAmountInput.trim() !== "" ? Number(pphAmountInput) : NaN;
  const pphAmount = Number.isFinite(parsedPphAmount) && parsedPphAmount >= 0 ? parsedPphAmount : 0;

  const taxes = useMemo(() => {
    let dpp: number;
    let ppnAmount: number;
    if (isPpnIncluded) {
      dpp = Math.round((totalBruto / (1 + ppnRate / 100)) * 100) / 100;
      ppnAmount = Math.round((totalBruto - dpp) * 100) / 100;
    } else {
      dpp = totalBruto;
      ppnAmount = Math.round((dpp * (ppnRate / 100)) * 100) / 100;
    }
    const totalNet = Math.round((dpp + ppnAmount - pphAmount) * 100) / 100;
    return { dpp, ppnAmount, pphAmount, totalNet };
  }, [totalBruto, isPpnIncluded, ppnRate, pphAmount]);

  const handleAddProgram = () => {
    setPrograms((prev) => [...prev, { promo_id: "", nominal: 0 }]);
  };

  const handleRemoveProgram = (idx: number) => {
    setPrograms((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleProgramChange = (
    idx: number,
    field: "promo_id" | "nominal",
    val: string | number
  ) => {
    setPrograms((prev) => {
      const next = [...prev];
      next[idx] = { ...next[idx], [field]: val };
      return next;
    });
  };

  const handleAddLinkedEntri = (entriId: string) => {
    if (!entriId) return;
    const found = (assignableEntri?.data ?? []).find((e) => e.id === entriId);
    if (!found || linkedEntries.some((l) => l.promo_entri_id === found.id)) {
      setPickedEntriId("");
      return;
    }
    const rem = found.outstanding_amount ?? found.nominal;
    setLinkedEntries((prev) => [
      ...prev,
      {
        promo_entri_id: found.id,
        promo_id: found.promo_id || "",
        kode_promo: found.kode_promo,
        outlet_name: found.outlet_name,
        no_dokumen: found.no_dokumen,
        remaining: rem,
        nominal: rem,
      },
    ]);
    setPickedEntriId("");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    if (!periodeMonth) {
      setErrorMsg("Periode bulan wajib diisi.");
      return;
    }
    if (!tglInput) {
      setErrorMsg("Tanggal input wajib diisi.");
      return;
    }
    if (pphAmountInput.trim() === "" || Number.isNaN(parsedPphAmount) || parsedPphAmount < 0) {
      setErrorMsg("Nominal PPh wajib diisi (isi 0 jika tidak ada PPh).");
      return;
    }
    if (!programs.length) {
      setErrorMsg("Minimal satu program promo wajib ditambahkan.");
      return;
    }
    for (let i = 0; i < programs.length; i++) {
      const p = programs[i];
      if (!p.promo_id) {
        setErrorMsg(`Program promo pada baris ke-${i + 1} belum dipilih.`);
        return;
      }
      if (!p.nominal || Number(p.nominal) <= 0) {
        setErrorMsg(`Nominal pada baris ke-${i + 1} harus lebih besar dari 0.`);
        return;
      }
      const matched = promoOptions.find((item) => item.id === p.promo_id);
      if (
        matched &&
        matched.budget_gross != null &&
        matched.budget_gross > 0 &&
        typeof matched.budget_remaining === "number"
      ) {
        const prevNominal =
          initial?.programs?.find((ip) => ip.promo_id === p.promo_id)?.nominal ?? 0;
        const avail = matched.budget_remaining + Number(prevNominal);
        if (Number(p.nominal) > avail + 0.01) {
          setErrorMsg(
            `Nominal promo ${matched.kode_promo} (${formatRupiah(Number(p.nominal))}) melebihi sisa budget (${formatRupiah(avail)}).`
          );
          return;
        }
      }
    }

    for (const line of linkedEntries) {
      if (!line.nominal || line.nominal <= 0) {
        setErrorMsg(`Nominal kwitansi ${line.no_dokumen || line.kode_promo} harus lebih dari 0.`);
        return;
      }
      if (line.nominal > line.remaining + 0.01) {
        setErrorMsg(
          `Nominal kwitansi ${line.no_dokumen || line.kode_promo} (${formatRupiah(line.nominal)}) melebihi sisa (${formatRupiah(line.remaining)}).`
        );
        return;
      }
    }

    setIsSubmitting(true);
    try {
      const programPayload: RealisasiProgramInput[] = programs.map((p) => ({
        promo_id: p.promo_id,
        nominal: Number(p.nominal),
      }));

      const parsedPembanding =
        totalPembanding.trim() === "" ? null : Number(totalPembanding);
      if (parsedPembanding !== null && (Number.isNaN(parsedPembanding) || parsedPembanding < 0)) {
        setErrorMsg("Nominal pembanding ND tidak boleh negatif.");
        setIsSubmitting(false);
        return;
      }

      if (initial) {
        await updateRealisasi(initial.id, {
          periode_month: periodeMonth,
          tgl_input: tglInput,
          kategori,
          catatan: catatan.trim() || null,
          no_nd: noNd.trim() || null,
          ...(initial.has_baris ? {} : { total_pembanding: parsedPembanding }),
          total_bruto: totalBruto,
          porsi_principal: totalBruto,
          porsi_distributor: 0,
          is_ppn_included: isPpnIncluded,
          ppn_rate: ppnRate,
          pph_amount: parsedPphAmount,
          programs: programPayload,
        });
      } else {
        await createManualRealisasi({
          division_id: activeDivisionId || undefined,
          periode_month: periodeMonth,
          tgl_input: tglInput,
          kategori,
          catatan: catatan.trim() || null,
          no_nd: noNd.trim() || null,
          total_bruto: totalBruto,
          total_pembanding: parsedPembanding,
          porsi_principal: totalBruto,
          porsi_distributor: 0,
          is_ppn_included: isPpnIncluded,
          ppn_rate: ppnRate,
          pph_amount: parsedPphAmount,
          programs: programPayload,
          ...(linkedEntries.length > 0
            ? {
                items: linkedEntries.map((item) => ({
                  promo_entri_id: item.promo_entri_id,
                  outlet_name: item.outlet_name || undefined,
                  no_dokumen: item.no_dokumen || undefined,
                  nilai_realisasi: item.nominal,
                })),
              }
            : {}),
        });
      }
      onSuccess();
      onClose();
    } catch (err) {
      setErrorMsg(
        getApiErrorMessage(
          err,
          initial ? "Gagal memperbarui realisasi." : "Gagal membuat realisasi."
        )
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <SettleModal
      open={isOpen}
      onClose={onClose}
      size="xl"
      title={initial ? "Edit Draf Realisasi" : "Buat Realisasi Baru"}
      description={
        initial
          ? "Ubah data draf realisasi dan alokasi program promo."
          : "Buat realisasi baru secara manual dengan alokasi program promo."
      }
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
            {isSubmitting && <Loader2 className="size-4 animate-spin" />}
            <span>{initial ? "Simpan Perubahan" : "Buat Realisasi"}</span>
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

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
              Periode Bulan *
            </label>
            <Input
              type="month"
              value={periodeMonth}
              onChange={(e) => setPeriodeMonth(e.target.value)}
              className="text-xs"
              required
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
              Tanggal Input *
            </label>
            <Input
              type="date"
              value={tglInput}
              onChange={(e) => setTglInput(e.target.value)}
              className="text-xs"
              required
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
              Kategori
            </label>
            <select
              value={kategori}
              onChange={(e) => setKategori(e.target.value)}
              className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-700 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200"
            >
              {KATEGORI_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
            Catatan
          </label>
          <textarea
            value={catatan}
            onChange={(e) => setCatatan(e.target.value)}
            placeholder="Catatan realisasi (opsional)..."
            rows={2}
            className="w-full rounded-lg border border-neutral-200 bg-white p-2.5 text-xs text-neutral-800 placeholder-neutral-400 focus:outline-none dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200"
          />
        </div>

        {/* Referensi ND Pembanding */}
        <div className="grid grid-cols-1 gap-3 rounded-xl border border-neutral-200/80 bg-neutral-50/50 p-3 sm:grid-cols-2 dark:border-neutral-800 dark:bg-neutral-800/30">
          <div>
            <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
              Nomor ND (Opsional)
            </label>
            <Input
              type="text"
              value={noNd}
              onChange={(e) => setNoNd(e.target.value)}
              placeholder="Mis. ND-FFI-2026-07-001"
              className="font-mono text-xs"
            />
          </div>

          {!initial?.has_baris ? (
            <div>
              <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Nominal Pembanding ND (Rp)
              </label>
              <Input
                type="number"
                min="0"
                step="0.01"
                value={totalPembanding}
                onChange={(e) => setTotalPembanding(e.target.value)}
                placeholder="Kosongkan jika belum ada ND"
                className="font-mono text-xs"
              />
            </div>
          ) : (
            <div className="flex items-center text-[11px] text-neutral-500 dark:text-neutral-400">
              Nilai pembanding per baris kwitansi dapat diisi langsung melalui tombol{" "}
              <strong className="mx-1 text-neutral-700 dark:text-neutral-200">Input / Edit ND</strong>{" "}
              pada halaman Detail Realisasi.
            </div>
          )}
        </div>

        {/* Program Promo rows */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <label className="text-xs font-semibold text-neutral-700 dark:text-neutral-300">
              Alokasi Program Promo *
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

          <div className="space-y-3">
            {programs.map((p, idx) => {
              const selectedPromo = promoOptions.find((item) => item.id === p.promo_id);
              const prevNominal =
                initial?.programs?.find((ip) => ip.promo_id === p.promo_id)?.nominal ?? 0;
              const maxNominal =
                typeof selectedPromo?.budget_remaining === "number"
                  ? selectedPromo.budget_remaining + Number(prevNominal)
                  : undefined;

              return (
                <div
                  key={idx}
                  className="grid grid-cols-[minmax(0,1fr)_140px_36px] items-start gap-2"
                >
                  <div className="min-w-0">
                    <SearchableSelect
                      value={p.promo_id}
                      onChange={(val) => handleProgramChange(idx, "promo_id", val)}
                      placeholder="Pilih program promo"
                      searchPlaceholder="Cari kode atau nama promo..."
                      options={promoOptions.map((promo) => ({
                        value: promo.id,
                        label: `${promo.kode_promo} - ${promo.nama_promo}`,
                        sublabel:
                          typeof promo.budget_remaining === "number"
                            ? `Sisa ${formatRupiah(promo.budget_remaining)}`
                            : "Budget belum diset",
                        keywords: `${promo.kode_promo} ${promo.nama_promo}`,
                      }))}
                    />
                    {p.promo_id && (
                      <div className="mt-1 text-[11px] text-neutral-500 dark:text-neutral-400">
                        {typeof selectedPromo?.budget_remaining === "number" ? (
                          <span>Sisa budget: {formatRupiah(selectedPromo.budget_remaining)}</span>
                        ) : (
                          <span>Budget belum diset</span>
                        )}
                      </div>
                    )}
                  </div>
                  <Input
                    type="number"
                    min="0"
                    max={maxNominal}
                    value={p.nominal === 0 && !p.promo_id ? "" : p.nominal}
                    onChange={(e) =>
                      handleProgramChange(idx, "nominal", Number(e.target.value))
                    }
                    placeholder="Nominal (Rp)"
                    className="h-9 text-xs"
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => handleRemoveProgram(idx)}
                    disabled={programs.length <= 1}
                    className="h-9 w-9 p-0 text-neutral-400 hover:text-danger-600 dark:hover:text-danger-400"
                  >
                    <Trash2 className="size-4" />
                  </Button>
                </div>
              );
            })}
          </div>
        </div>

        {/* Optional Approved Entri Promo Lines */}
        {!initial && (
          <div className="space-y-2 rounded-xl border border-neutral-200/80 bg-neutral-50/40 p-3 dark:border-neutral-800 dark:bg-neutral-800/30">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Tautkan Kwitansi Entri Promo Disetujui (Opsional)
              </label>
              <span className="text-[11px] text-neutral-500">
                Pilih jika ingin mengurangi outstanding kwitansi tertentu secara parsial/penuh
              </span>
            </div>
            <SearchableSelect
              value={pickedEntriId}
              onChange={(val) => handleAddLinkedEntri(val)}
              placeholder="Tambah kwitansi entri promo disetujui..."
              searchPlaceholder="Cari kode promo, outlet, atau no dokumen..."
              options={(assignableEntri?.data ?? [])
                .filter((e) => !linkedEntries.some((l) => l.promo_entri_id === e.id))
                .map((e) => ({
                  value: e.id,
                  label: `${e.kode_promo} · ${e.no_dokumen || "Tanpa No. Dokumen"}`,
                  sublabel: `${e.outlet_name || "-"} · Sisa ${formatRupiah(e.outstanding_amount ?? e.nominal)}`,
                  keywords: `${e.kode_promo} ${e.nama_promo} ${e.outlet_name ?? ""} ${e.no_dokumen ?? ""}`,
                }))}
            />
            {linkedEntries.length > 0 && (
              <div className="space-y-2 pt-1">
                {linkedEntries.map((item, idx) => (
                  <div
                    key={item.promo_entri_id}
                    className="grid grid-cols-[minmax(0,1fr)_140px_36px] items-center gap-2 rounded-lg border border-neutral-200 bg-white p-2 dark:border-neutral-700 dark:bg-neutral-900"
                  >
                    <div className="min-w-0 text-xs">
                      <div className="truncate font-medium text-neutral-800 dark:text-neutral-200">
                        {item.kode_promo} · {item.no_dokumen || "-"}
                      </div>
                      <div className="truncate text-[11px] text-neutral-500">
                        {item.outlet_name || "-"} · Maks sisa {formatRupiah(item.remaining)}
                      </div>
                    </div>
                    <Input
                      type="number"
                      min="0"
                      max={item.remaining}
                      step="any"
                      value={item.nominal}
                      onChange={(e) => {
                        const val = Number(e.target.value) || 0;
                        setLinkedEntries((prev) =>
                          prev.map((row, i) => (i === idx ? { ...row, nominal: val } : row))
                        );
                      }}
                      className="h-8 text-xs font-mono"
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() =>
                        setLinkedEntries((prev) => prev.filter((_, i) => i !== idx))
                      }
                      className="h-8 w-8 p-0 text-neutral-400 hover:text-danger-600"
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Total Bruto & Tax Summary */}
        <div className="space-y-3 rounded-xl border border-neutral-200 bg-neutral-50/70 p-4 dark:border-neutral-800 dark:bg-neutral-800/40">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-neutral-600 dark:text-neutral-400">
              Total Realisasi Bruto
            </span>
            <span className="font-mono text-sm font-bold text-neutral-900 dark:text-white">
              {formatRupiah(totalBruto)}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3 border-t border-neutral-200/60 pt-2 dark:border-neutral-700/60">
            <div>
              <label className="text-[11px] font-medium text-neutral-500">
                Tarif PPN (%)
              </label>
              <Input
                type="number"
                min="0"
                max="100"
                step="0.1"
                value={ppnRate}
                onChange={(e) => setPpnRate(Number(e.target.value))}
                className="mt-1 h-8 text-xs"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-neutral-500">
                Nominal PPh (Rp) *
              </label>
              <Input
                type="number"
                min="0"
                step="any"
                placeholder="0 (isi 0 jika tidak ada)"
                value={pphAmountInput}
                onChange={(e) => setPphAmountInput(e.target.value)}
                required
                className="mt-1 h-8 text-xs font-mono"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2 border-t border-neutral-200/60 pt-2 text-center sm:grid-cols-4 dark:border-neutral-700/60">
            <div className="rounded-lg bg-white p-2 shadow-xs dark:bg-neutral-900">
              <div className="text-[10px] text-neutral-500">DPP</div>
              <div className="truncate font-mono text-xs font-semibold text-neutral-800 dark:text-neutral-200">
                {formatRupiah(taxes.dpp)}
              </div>
            </div>
            <div className="rounded-lg bg-white p-2 shadow-xs dark:bg-neutral-900">
              <div className="text-[10px] text-neutral-500">PPN ({ppnRate}%)</div>
              <div className="truncate font-mono text-xs font-semibold text-neutral-800 dark:text-neutral-200">
                {formatRupiah(taxes.ppnAmount)}
              </div>
            </div>
            <div className="rounded-lg bg-white p-2 shadow-xs dark:bg-neutral-900">
              <div className="text-[10px] text-neutral-500">PPh (Manual)</div>
              <div className="truncate font-mono text-xs font-semibold text-neutral-800 dark:text-neutral-200">
                {formatRupiah(taxes.pphAmount)}
              </div>
            </div>
            <div className="rounded-lg bg-white p-2 shadow-xs dark:bg-neutral-900">
              <div className="text-[10px] text-neutral-500">Total Net</div>
              <div className="truncate font-mono text-xs font-bold text-primary-600 dark:text-primary-400">
                {formatRupiah(taxes.totalNet)}
              </div>
            </div>
          </div>
        </div>
      </form>
    </SettleModal>
  );
}
