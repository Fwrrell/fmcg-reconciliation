import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, Loader2, Plus, Search, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { createCnUsage, searchCreditNotes } from "@/services/cn";
import type { CnSearchItem, CnUsageDetail, CreateCnUsagePayload } from "@/types/cn";
import { formatRupiah } from "@/lib/promo";
import { getApiErrorCode, getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

interface CnUsageCreateModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: (created: CnUsageDetail) => void;
}

interface DoDraftRow {
  no_do: string;
  nilai: string;
  keterangan: string;
}

interface CnDraftRow {
  credit_note_id: string;
  label: string;
  sisa: number;
  nominal: string;
}

function AvailableCnTypeahead({
  divisionId,
  value,
  selectedLabel,
  excludedIds,
  onSelect,
}: {
  divisionId: string;
  value: string;
  selectedLabel: string;
  excludedIds: string[];
  onSelect: (cn: CnSearchItem) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);

  const { data = [], isFetching } = useQuery({
    queryKey: ["cn-usage-cn-picker", divisionId, query],
    queryFn: () => searchCreditNotes(query.trim(), 30, { for_assign: true }),
    enabled: Boolean(divisionId) && open,
  });

  useEffect(() => {
    function handleOutside(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    if (open) {
      document.addEventListener("mousedown", handleOutside);
    }
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [open]);

  const available = data.filter(
    (cn) =>
      (cn.sisa ?? cn.total_cn) > 0 &&
      cn.total_cn > 0 &&
      (!excludedIds.includes(cn.id) || cn.id === value),
  );

  return (
    <div className="relative min-w-0" ref={containerRef}>
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex h-9 w-full items-center justify-between gap-2 rounded-lg border border-neutral-200 bg-white px-3 text-left text-xs text-neutral-800 hover:border-neutral-300 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-100"
      >
        <span className="truncate">
          {value ? selectedLabel : "Pilih CN dengan sisa > 0..."}
        </span>
        <Search className="size-3.5 shrink-0 text-neutral-400" />
      </button>

      {open && (
        <div className="absolute left-0 top-full z-30 mt-1 w-full min-w-[280px] rounded-xl border border-neutral-200 bg-white p-2 shadow-lg dark:border-neutral-700 dark:bg-neutral-900">
          <div className="relative mb-2">
            <Search className="absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-neutral-400" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ketik nomor CN..."
              className="h-8 pl-8 text-xs"
              autoFocus
            />
          </div>
          <div className="max-h-48 space-y-1 overflow-y-auto">
            {isFetching ? (
              <div className="px-2 py-3 text-center text-xs text-neutral-500">
                Mencari CN...
              </div>
            ) : available.length === 0 ? (
              <div className="px-2 py-3 text-center text-xs text-neutral-500">
                Tidak ada CN dengan sisa saldo &gt; 0.
              </div>
            ) : (
              available.map((cn) => (
                <button
                  key={cn.id}
                  type="button"
                  onClick={() => {
                    onSelect(cn);
                    setOpen(false);
                  }}
                  className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-xs hover:bg-neutral-100 dark:hover:bg-neutral-800"
                >
                  <div className="min-w-0">
                    <div className="truncate font-mono font-semibold text-neutral-900 dark:text-neutral-100">
                      {cn.no_cn}
                    </div>
                    <div className="text-[11px] text-neutral-500">
                      {cn.tgl_cn || "-"} • {cn.status}
                    </div>
                  </div>
                  <div className="ml-2 shrink-0 text-right">
                    <div className="font-mono text-[11px] font-semibold text-emerald-600 dark:text-emerald-400">
                      Sisa: {formatRupiah(cn.sisa ?? cn.total_cn)}
                    </div>
                    <div className="font-mono text-[10px] text-neutral-400">
                      Total: {formatRupiah(cn.total_cn)}
                    </div>
                  </div>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export function CnUsageCreateModal({
  isOpen,
  onClose,
  onSuccess,
}: CnUsageCreateModalProps) {
  const activeDivisionId = useAuthStore((s) => s.activeDivisionId) ?? "";

  const [noUsage, setNoUsage] = useState("");
  const [tglBayar, setTglBayar] = useState(() =>
    new Date().toISOString().slice(0, 10),
  );
  const [unit, setUnit] = useState("");
  const [catatan, setCatatan] = useState("");

  const [doRows, setDoRows] = useState<DoDraftRow[]>([
    { no_do: "", nilai: "", keterangan: "" },
  ]);
  const [cnRows, setCnRows] = useState<CnDraftRow[]>([
    { credit_note_id: "", label: "", sisa: 0, nominal: "" },
  ]);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);

  const sumPotongan = useMemo(
    () => doRows.reduce((sum, r) => sum + (Number(r.nilai) || 0), 0),
    [doRows],
  );

  const sumCn = useMemo(() => {
    if (cnRows.length === 1 && cnRows[0].nominal.trim() === "") {
      return sumPotongan;
    }
    return cnRows.reduce((sum, r) => sum + (Number(r.nominal) || 0), 0);
  }, [cnRows, sumPotongan]);

  const residual = Math.round((sumPotongan - sumCn) * 100) / 100;

  if (!isOpen) return null;

  const resetForm = () => {
    setNoUsage("");
    setTglBayar(new Date().toISOString().slice(0, 10));
    setUnit("");
    setCatatan("");
    setDoRows([{ no_do: "", nilai: "", keterangan: "" }]);
    setCnRows([{ credit_note_id: "", label: "", sisa: 0, nominal: "" }]);
    setErrorMsg(null);
    setErrorCode(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setErrorCode(null);

    if (doRows.length === 0) {
      setErrorMsg("Minimal 1 baris DO wajib diisi.");
      return;
    }
    for (let i = 0; i < doRows.length; i++) {
      if (!doRows[i].no_do.trim()) {
        setErrorMsg(`Nomor DO pada baris ke-${i + 1} wajib diisi.`);
        return;
      }
      if (doRows[i].nilai.trim() === "" || Number(doRows[i].nilai) === 0) {
        setErrorMsg(`Nilai potongan pada baris ke-${i + 1} tidak boleh kosong/0.`);
        return;
      }
    }

    for (let i = 0; i < cnRows.length; i++) {
      if (!cnRows[i].credit_note_id) {
        setErrorMsg(`Pilih CN pada baris ke-${i + 1}.`);
        return;
      }
      if (cnRows.length > 1 && cnRows[i].nominal.trim() === "") {
        setErrorMsg(`Nominal pemakaian CN pada baris ke-${i + 1} wajib diisi.`);
        return;
      }
      const requested =
        cnRows.length === 1 && cnRows[i].nominal.trim() === ""
          ? sumPotongan
          : Number(cnRows[i].nominal);
      if (requested > cnRows[i].sisa + 1) {
        setErrorMsg(
          `Nominal pemakaian (${formatRupiah(requested)}) melebihi sisa saldo CN (${formatRupiah(cnRows[i].sisa)}).`
        );
        return;
      }
    }

    const cnIds = cnRows.map((r) => r.credit_note_id);
    const hasExplicitCnAmounts =
      cnRows.length > 1 || cnRows.some((r) => r.nominal.trim() !== "");
    const cnAmounts: Record<string, number> | undefined = hasExplicitCnAmounts
      ? Object.fromEntries(
          cnRows.map((r) => [r.credit_note_id, Number(r.nominal)]),
        )
      : undefined;

    const payload: CreateCnUsagePayload = {
      ...(noUsage.trim() ? { no_usage: noUsage.trim() } : {}),
      tgl_bayar: tglBayar,
      ...(unit.trim() ? { unit: unit.trim() } : {}),
      ...(catatan.trim() ? { catatan: catatan.trim() } : {}),
      items: doRows.map((r) => ({
        no_do: r.no_do.trim(),
        nilai: Number(r.nilai),
        ...(r.keterangan.trim() ? { keterangan: r.keterangan.trim() } : {}),
      })),
      cn_ids: cnIds,
      ...(cnAmounts ? { cn_amounts: cnAmounts } : {}),
    };

    setIsSubmitting(true);
    try {
      const created = await createCnUsage(payload);
      resetForm();
      onSuccess(created);
      onClose();
    } catch (err) {
      setErrorCode(getApiErrorCode(err));
      setErrorMsg(getApiErrorMessage(err, "Gagal menyimpan dokumen pemakaian CN."));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
      <div className="relative max-h-[90vh] w-full max-w-3xl overflow-y-auto overflow-x-hidden rounded-2xl border border-neutral-200 bg-white p-6 shadow-2xl dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex items-center justify-between border-b border-neutral-100 pb-4 dark:border-neutral-800">
          <div>
            <h2 className="text-lg font-bold text-neutral-900 dark:text-white">
              Input Pemakaian CN
            </h2>
            <p className="text-xs text-neutral-500">
              Catat pemakaian Credit Note terhadap daftar nomor DO / Kwitansi / Invoice.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-neutral-400 hover:bg-neutral-100 hover:text-neutral-700 dark:hover:bg-neutral-800 dark:hover:text-neutral-200"
          >
            <X className="size-5" />
          </button>
        </div>

        {errorMsg && (
          <div className="mt-4 flex items-start gap-2 rounded-xl bg-red-50 p-3 text-xs text-red-700 dark:bg-red-950/30 dark:text-red-300">
            <AlertCircle className="mt-0.5 size-4 shrink-0" />
            <div>
              {errorCode && (
                <span className="mr-1.5 inline-block rounded bg-red-100 px-1.5 py-0.5 font-mono text-[10px] font-bold text-red-800 dark:bg-red-900/60 dark:text-red-200">
                  {errorCode}
                </span>
              )}
              <span>{errorMsg}</span>
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                No Pemakaian (Opsional)
              </label>
              <Input
                placeholder="Kosongkan untuk penomoran otomatis"
                value={noUsage}
                onChange={(e) => setNoUsage(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Tanggal Bayar *
              </label>
              <Input
                type="date"
                value={tglBayar}
                onChange={(e) => setTglBayar(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Unit (Opsional)
              </label>
              <Input
                placeholder="Mis. KINO / FFI"
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
              />
            </div>
          </div>

          {/* Baris DO */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Baris DO / Dokumen Potongan * (input angka positif)
              </label>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() =>
                  setDoRows((prev) => [
                    ...prev,
                    { no_do: "", nilai: "", keterangan: "" },
                  ])
                }
                className="h-7 gap-1 px-2 text-xs"
              >
                <Plus className="size-3.5" />
                <span>Tambah DO</span>
              </Button>
            </div>

            <div className="space-y-2">
              {doRows.map((row, idx) => (
                <div
                  key={idx}
                  className="grid grid-cols-[minmax(0,1.2fr)_160px_minmax(0,1fr)_36px] items-center gap-2"
                >
                  <Input
                    placeholder="No DO / Kwitansi"
                    value={row.no_do}
                    onChange={(e) =>
                      setDoRows((prev) =>
                        prev.map((r, i) =>
                          i === idx ? { ...r, no_do: e.target.value } : r,
                        ),
                      )
                    }
                    className="font-mono text-xs"
                  />
                  <Input
                    type="number"
                    step="0.01"
                    placeholder="Potongan (Rp)"
                    value={row.nilai}
                    onChange={(e) =>
                      setDoRows((prev) =>
                        prev.map((r, i) =>
                          i === idx ? { ...r, nilai: e.target.value } : r,
                        ),
                      )
                    }
                    className="font-mono text-xs"
                  />
                  <Input
                    placeholder="Keterangan (opsional)"
                    value={row.keterangan}
                    onChange={(e) =>
                      setDoRows((prev) =>
                        prev.map((r, i) =>
                          i === idx ? { ...r, keterangan: e.target.value } : r,
                        ),
                      )
                    }
                    className="text-xs"
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      setDoRows((prev) => prev.filter((_, i) => i !== idx))
                    }
                    disabled={doRows.length <= 1}
                    className="text-red-600 hover:bg-red-50"
                  >
                    <Trash2 className="size-4" />
                  </Button>
                </div>
              ))}
            </div>
          </div>

          {/* CN Picker */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Credit Note yang Dipakai * (sisa saldo &gt; 0)
              </label>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() =>
                  setCnRows((prev) => [
                    ...prev,
                    { credit_note_id: "", label: "", sisa: 0, nominal: "" },
                  ])
                }
                className="h-7 gap-1 px-2 text-xs"
              >
                <Plus className="size-3.5" />
                <span>Tambah CN</span>
              </Button>
            </div>

            <div className="space-y-2">
              {cnRows.map((row, idx) => (
                <div
                  key={idx}
                  className="grid grid-cols-[minmax(0,1fr)_180px_36px] items-center gap-2"
                >
                  <AvailableCnTypeahead
                    divisionId={activeDivisionId}
                    value={row.credit_note_id}
                    selectedLabel={row.label}
                    excludedIds={cnRows.map((r) => r.credit_note_id).filter(Boolean)}
                    onSelect={(cn) => {
                      const sisaVal = cn.sisa ?? cn.total_cn;
                      setCnRows((prev) =>
                        prev.map((r, i) =>
                          i === idx
                            ? {
                                ...r,
                                credit_note_id: cn.id,
                                label: `${cn.no_cn} (Sisa ${formatRupiah(sisaVal)})`,
                                sisa: sisaVal,
                              }
                            : r,
                        ),
                      );
                    }}
                  />
                  <Input
                    type="number"
                    step="0.01"
                    placeholder={
                      cnRows.length === 1 ? "Otomatis = Σ potongan" : "Nominal CN"
                    }
                    value={row.nominal}
                    onChange={(e) =>
                      setCnRows((prev) =>
                        prev.map((r, i) =>
                          i === idx ? { ...r, nominal: e.target.value } : r,
                        ),
                      )
                    }
                    className="font-mono text-xs"
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      setCnRows((prev) => prev.filter((_, i) => i !== idx))
                    }
                    disabled={cnRows.length <= 1}
                    className="text-red-600 hover:bg-red-50"
                  >
                    <Trash2 className="size-4" />
                  </Button>
                </div>
              ))}
            </div>

            {/* Live balance preview */}
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-neutral-50 px-3 py-2 text-xs text-neutral-600 dark:bg-neutral-800 dark:text-neutral-300">
              <span>
                Σ Potongan DO:{" "}
                <strong className="font-mono text-neutral-900 dark:text-white">
                  {formatRupiah(sumPotongan)}
                </strong>{" "}
                / Σ CN:{" "}
                <strong className="font-mono text-neutral-900 dark:text-white">
                  {formatRupiah(sumCn)}
                </strong>
              </span>
              <span>
                Selisih:{" "}
                <strong
                  className={`font-mono ${
                    Math.abs(residual) <= 1
                      ? "text-emerald-600 dark:text-emerald-400"
                      : "text-amber-600 dark:text-amber-400"
                  }`}
                >
                  {formatRupiah(residual)}
                </strong>
              </span>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
              Catatan
            </label>
            <Input
              placeholder="Catatan tambahan (opsional)"
              value={catatan}
              onChange={(e) => setCatatan(e.target.value)}
            />
          </div>

          <div className="flex justify-end gap-3 border-t border-neutral-100 pt-4 dark:border-neutral-800">
            <Button
              type="button"
              variant="outline"
              onClick={onClose}
              disabled={isSubmitting}
            >
              Batal
            </Button>
            <Button type="submit" variant="default" disabled={isSubmitting}>
              {isSubmitting ? <Loader2 className="mr-2 size-4 animate-spin" /> : null}
              <span>Simpan Pemakaian</span>
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
