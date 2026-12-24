import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, Calculator, Loader2, Plus, Search, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { listClaims } from "@/services/claim";
import { createCreditNote } from "@/services/cn";
import type { CnJenis, CreateCnPayload } from "@/types/cn";
import type { Claim } from "@/types/finance";
import { formatRupiah } from "@/lib/promo";
import { getApiErrorCode, getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

interface CnCreateModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  defaultJenis?: CnJenis;
}

interface AlokasiDraftRow {
  claim_id: string;
  claim_label: string;
  nominal: string;
}

function ClaimTypeahead({
  divisionId,
  value,
  selectedLabel,
  onSelect,
}: {
  divisionId: string;
  value: string;
  selectedLabel: string;
  onSelect: (claim: Claim) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);

  const { data, isFetching } = useQuery({
    queryKey: ["cn-claim-typeahead", divisionId, query],
    queryFn: () =>
      listClaims({
        division_id: divisionId || undefined,
        q: query.trim() || undefined,
        for_assign: true,
        size: 20,
      }),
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

  const claims = data?.data ?? [];

  return (
    <div className="relative min-w-0" ref={containerRef}>
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex h-9 w-full items-center justify-between gap-2 rounded-lg border border-neutral-200 bg-white px-3 text-left text-xs text-neutral-800 hover:border-neutral-300 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-100"
      >
        <span className="truncate">
          {value ? selectedLabel : "Cari & pilih nomor klaim..."}
        </span>
        <Search className="size-3.5 shrink-0 text-neutral-400" />
      </button>

      {open && (
        <div className="absolute left-0 top-full z-30 mt-1 w-full min-w-[260px] rounded-xl border border-neutral-200 bg-white p-2 shadow-lg dark:border-neutral-700 dark:bg-neutral-900">
          <div className="relative mb-2">
            <Search className="absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-neutral-400" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ketik nomor klaim..."
              className="h-8 pl-8 text-xs"
              autoFocus
            />
          </div>
          <div className="max-h-48 overflow-y-auto space-y-1">
            {isFetching ? (
              <div className="px-2 py-3 text-center text-xs text-neutral-500">
                Mencari klaim...
              </div>
            ) : claims.length === 0 ? (
              <div className="px-2 py-3 text-center text-xs text-neutral-500">
                Klaim tidak ditemukan.
              </div>
            ) : (
              claims.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => {
                    onSelect(c);
                    setOpen(false);
                  }}
                  className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-xs hover:bg-neutral-100 dark:hover:bg-neutral-800"
                >
                  <div className="min-w-0">
                    <div className="font-mono font-semibold text-neutral-900 dark:text-neutral-100 truncate">
                      {c.no_claim}
                    </div>
                    <div className="text-[11px] text-neutral-500">
                      {c.tgl_claim} • {c.status}
                    </div>
                  </div>
                  <span className="ml-2 shrink-0 text-right">
                    <div className="font-mono text-[11px] font-semibold text-primary-600 dark:text-primary-400">
                      Sisa: {formatRupiah(c.cn_remaining ?? c.total_claim)}
                    </div>
                    <div className="font-mono text-[10px] text-neutral-400">
                      Total: {formatRupiah(c.total_claim)}
                    </div>
                  </span>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export function CnCreateModal({
  isOpen,
  onClose,
  onSuccess,
  defaultJenis,
}: CnCreateModalProps) {
  const activeDivisionId = useAuthStore((s) => s.activeDivisionId) ?? "";

  const [noCn, setNoCn] = useState("");
  const [tglCn, setTglCn] = useState(() => new Date().toISOString().slice(0, 10));
  const [jenis, setJenis] = useState<CnJenis>("CN");
  const [transferAccount, setTransferAccount] = useState("");
  const [totalCnInput, setTotalCnInput] = useState("");
  const [showTaxFields, setShowTaxFields] = useState(false);
  const [dppInput, setDppInput] = useState("");
  const [ppnInput, setPpnInput] = useState("");
  const [pphInput, setPphInput] = useState("");
  const [catatan, setCatatan] = useState("");

  const [rows, setRows] = useState<AlokasiDraftRow[]>([
    { claim_id: "", claim_label: "", nominal: "" },
  ]);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [fr66Warning, setFr66Warning] = useState<{
    message: string;
    warnings: { no_claim: string; ceiling: number; projected_total: number; excess_amount: number }[];
  } | null>(null);

  const effectiveJenis: CnJenis = defaultJenis ?? jenis;
  const isTf = effectiveJenis === "TF";

  const hasTaxInput = showTaxFields && (dppInput !== "" || ppnInput !== "" || pphInput !== "");

  const effectiveTotalCn = useMemo(() => {
    if (hasTaxInput) {
      const dpp = Number(dppInput) || 0;
      const ppn = Number(ppnInput) || 0;
      const pph = Number(pphInput) || 0;
      return Math.round((dpp + ppn - pph) * 100) / 100;
    }
    return Number(totalCnInput) || 0;
  }, [hasTaxInput, dppInput, ppnInput, pphInput, totalCnInput]);

  const totalAlokasi = useMemo(() => {
    if (rows.length === 1 && rows[0].nominal.trim() === "") {
      return effectiveTotalCn;
    }
    return rows.reduce((sum, r) => sum + (Number(r.nominal) || 0), 0);
  }, [rows, effectiveTotalCn]);

  const residual = Math.round((effectiveTotalCn - totalAlokasi) * 100) / 100;

  if (!isOpen) return null;

  const handleAddRow = () => {
    setRows((prev) => [...prev, { claim_id: "", claim_label: "", nominal: "" }]);
  };

  const handleRemoveRow = (idx: number) => {
    setRows((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleSelectClaim = (idx: number, claim: Claim) => {
    setRows((prev) =>
      prev.map((row, i) =>
        i === idx
          ? {
              ...row,
              claim_id: claim.id,
              claim_label: `${claim.no_claim} (${formatRupiah(claim.total_claim)})`,
            }
          : row,
      ),
    );
  };

  const handleNominalChange = (idx: number, value: string) => {
    setRows((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, nominal: value } : row)),
    );
  };

  const resetForm = () => {
    setNoCn("");
    setTglCn(new Date().toISOString().slice(0, 10));
    setJenis(defaultJenis ?? "CN");
    setTransferAccount("");
    setTotalCnInput("");
    setShowTaxFields(false);
    setDppInput("");
    setPpnInput("");
    setPphInput("");
    setCatatan("");
    setRows([{ claim_id: "", claim_label: "", nominal: "" }]);
    setErrorMsg(null);
    setErrorCode(null);
  };

  const buildPayload = (confirmOverClaim = false): CreateCnPayload | null => {
    setErrorMsg(null);
    setErrorCode(null);

    if (!noCn.trim()) {
      setErrorMsg(isTf ? "Nomor Transfer wajib diisi." : "Nomor CN wajib diisi.");
      return null;
    }
    if (effectiveTotalCn <= 0) {
      setErrorMsg(
        isTf
          ? "Total Transfer harus lebih besar dari 0."
          : "Total CN harus lebih besar dari 0.",
      );
      return null;
    }
    for (let i = 0; i < rows.length; i++) {
      if (!rows[i].claim_id) {
        setErrorMsg(`Pilih klaim pada baris alokasi ke-${i + 1}.`);
        return null;
      }
      if (rows.length > 1 && rows[i].nominal.trim() === "") {
        setErrorMsg(`Nominal alokasi pada baris ke-${i + 1} wajib diisi.`);
        return null;
      }
    }

    const payload: CreateCnPayload = {
      no_cn: noCn.trim(),
      tgl_cn: tglCn,
      jenis: effectiveJenis,
      ...(isTf && transferAccount.trim()
        ? { transfer_account: transferAccount.trim() }
        : {}),
      catatan: catatan.trim() || undefined,
      ...(confirmOverClaim ? { confirm_over_claim: true } : {}),
      alokasi: rows.map((r) => ({
        claim_id: r.claim_id,
        ...(r.nominal.trim() !== "" ? { nominal: Number(r.nominal) } : {}),
      })),
    };

    if (hasTaxInput) {
      payload.dpp = Number(dppInput) || 0;
      payload.ppn_amount = Number(ppnInput) || 0;
      payload.pph_amount = Number(pphInput) || 0;
    } else {
      payload.total_cn = Number(totalCnInput);
    }
    return payload;
  };

  const executeCreate = async (confirmOverClaim = false) => {
    const payload = buildPayload(confirmOverClaim);
    if (!payload) return;

    setIsSubmitting(true);
    try {
      await createCreditNote(payload);
      setFr66Warning(null);
      resetForm();
      onSuccess();
      onClose();
    } catch (err: any) {
      const code = getApiErrorCode(err);
      const msg = getApiErrorMessage(
        err,
        isTf ? "Gagal menyimpan Pembayaran Transfer." : "Gagal menyimpan Credit Note.",
      );
      if (code === "CLAIM_ALLOCATION_WARNING_CONFIRM_REQUIRED" && !confirmOverClaim) {
        setFr66Warning({
          message: msg,
          warnings: err?.response?.data?.error?.details?.warnings || [],
        });
        setErrorCode(null);
        setErrorMsg(null);
      } else {
        setErrorCode(code);
        setErrorMsg(msg);
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFr66Warning(null);
    await executeCreate(false);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
      <div className="relative max-h-[90vh] w-full max-w-2xl overflow-y-auto overflow-x-hidden rounded-2xl border border-neutral-200 bg-white p-6 shadow-2xl dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex items-center justify-between border-b border-neutral-100 pb-4 dark:border-neutral-800">
          <div>
            <h2 className="text-lg font-bold text-neutral-900 dark:text-white">
              {isTf ? "Input Pembayaran Transfer (TF)" : "Input Credit Note (CN)"}
            </h2>
            <p className="text-xs text-neutral-500">
              {isTf
                ? "Catat pembayaran transfer manual dan alokasikan nominal ke satu atau lebih klaim."
                : "Catat Credit Note manual dan alokasikan nominal ke satu atau lebih klaim."}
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

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                {isTf ? "No. Transfer *" : "No. CN *"}
              </label>
              <Input
                placeholder={isTf ? "Contoh: TF000000-000001" : "Contoh: CN000000-000001"}
                value={noCn}
                onChange={(e) => setNoCn(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                {isTf ? "Tanggal Transfer *" : "Tanggal CN *"}
              </label>
              <Input
                type="date"
                value={tglCn}
                onChange={(e) => setTglCn(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                {isTf ? "Total Transfer (Rp) *" : "Total CN (Rp) *"}
              </label>
              <Input
                type="number"
                step="0.01"
                min="0"
                placeholder="0"
                disabled={hasTaxInput}
                value={hasTaxInput ? String(effectiveTotalCn) : totalCnInput}
                onChange={(e) => setTotalCnInput(e.target.value)}
                required={!hasTaxInput}
              />
            </div>
          </div>

          <div className={`grid grid-cols-1 gap-3 ${isTf ? "sm:grid-cols-2" : ""}`}>
            <div>
              <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Jenis *
              </label>
              <select
                value={effectiveJenis}
                disabled={Boolean(defaultJenis)}
                onChange={(e) => setJenis(e.target.value as CnJenis)}
                className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-700 disabled:cursor-not-allowed disabled:bg-neutral-100 disabled:opacity-80 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200 dark:disabled:bg-neutral-800/60"
              >
                <option value="CN">CN (Credit Note)</option>
                <option value="TF">TF (Transfer)</option>
              </select>
            </div>
            {isTf && (
              <div>
                <label className="mb-1 block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                  No. Rekening (Opsional)
                </label>
                <Input
                  placeholder="Contoh: BCA 1234567890"
                  value={transferAccount}
                  onChange={(e) => setTransferAccount(e.target.value)}
                />
              </div>
            )}
          </div>

          <div className="rounded-xl border border-neutral-200 bg-neutral-50/70 p-3 dark:border-neutral-800 dark:bg-neutral-800/40">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                <Calculator className="size-3.5" />
                Komponen Pajak Opsional (DPP / PPN / PPh)
              </span>
              <button
                type="button"
                onClick={() => setShowTaxFields((prev) => !prev)}
                className="text-xs font-medium text-primary-600 hover:underline dark:text-primary-400"
              >
                {showTaxFields ? "Sembunyikan" : "Isi manual"}
              </button>
            </div>

            {showTaxFields && (
              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-[11px] text-neutral-600 dark:text-neutral-400">
                    DPP
                  </label>
                  <Input
                    type="number"
                    step="0.01"
                    placeholder="0"
                    value={dppInput}
                    onChange={(e) => setDppInput(e.target.value)}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-neutral-600 dark:text-neutral-400">
                    PPN
                  </label>
                  <Input
                    type="number"
                    step="0.01"
                    placeholder="0"
                    value={ppnInput}
                    onChange={(e) => setPpnInput(e.target.value)}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-neutral-600 dark:text-neutral-400">
                    PPh
                  </label>
                  <Input
                    type="number"
                    step="0.01"
                    placeholder="0"
                    value={pphInput}
                    onChange={(e) => setPphInput(e.target.value)}
                  />
                </div>
              </div>
            )}
          </div>

          {/* Alokasi Klaim Editor */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Alokasi Klaim *
              </label>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleAddRow}
                className="h-7 gap-1 px-2 text-xs"
              >
                <Plus className="size-3.5" />
                <span>Tambah klaim</span>
              </Button>
            </div>

            <div className="space-y-2">
              {rows.map((row, idx) => (
                <div
                  key={idx}
                  className="grid grid-cols-[minmax(0,1fr)_170px_36px] items-center gap-2"
                >
                  <ClaimTypeahead
                    divisionId={activeDivisionId}
                    value={row.claim_id}
                    selectedLabel={row.claim_label}
                    onSelect={(claim) => handleSelectClaim(idx, claim)}
                  />
                  <Input
                    type="number"
                    step="0.01"
                    placeholder={
                      rows.length === 1
                        ? isTf
                          ? "Otomatis = Total Transfer"
                          : "Otomatis = Total CN"
                        : "Nominal alokasi"
                    }
                    value={row.nominal}
                    onChange={(e) => handleNominalChange(idx, e.target.value)}
                    className="w-full text-xs font-mono"
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => handleRemoveRow(idx)}
                    disabled={rows.length <= 1}
                    className="text-red-600 hover:bg-red-50"
                  >
                    <Trash2 className="size-4" />
                  </Button>
                </div>
              ))}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-neutral-50 px-3 py-2 text-xs text-neutral-600 dark:bg-neutral-800 dark:text-neutral-300">
              <span>
                Σ alokasi:{" "}
                <strong className="font-mono text-neutral-900 dark:text-white">
                  {formatRupiah(totalAlokasi)}
                </strong>{" "}
                / {isTf ? "Total Transfer:" : "Total CN:"}{" "}
                <strong className="font-mono text-neutral-900 dark:text-white">
                  {formatRupiah(effectiveTotalCn)}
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

          {fr66Warning && (
            <div className="space-y-2.5 rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
              <div className="font-semibold">
                Peringatan Batas Tagihan Claim
              </div>
              <p>{fr66Warning.message}</p>
              {fr66Warning.warnings.length > 0 && (
                <ul className="list-disc pl-4 space-y-0.5 text-[11px]">
                  {fr66Warning.warnings.map((w, idx) => (
                    <li key={idx}>
                      Claim <strong>{w.no_claim}</strong>: batas {formatRupiah(w.ceiling)}, total alokasi akan menjadi{" "}
                      {formatRupiah(w.projected_total)} (lebih {formatRupiah(w.excess_amount)}).
                    </li>
                  ))}
                </ul>
              )}
              <div className="flex flex-wrap items-center gap-2 pt-1">
                <Button
                  type="button"
                  size="sm"
                  onClick={() => void executeCreate(true)}
                  disabled={isSubmitting}
                  className="bg-amber-600 text-white hover:bg-amber-700 whitespace-nowrap"
                >
                  Konfirmasi & Tetap Simpan 
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setFr66Warning(null)}
                  disabled={isSubmitting}
                >
                  Ubah Nominal
                </Button>
              </div>
            </div>
          )}

          <div className="flex justify-end gap-3 border-t border-neutral-100 pt-4 dark:border-neutral-800">
            <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
              Batal
            </Button>
            <Button type="submit" variant="default" disabled={isSubmitting} className="whitespace-nowrap">
              {isSubmitting ? <Loader2 className="mr-2 size-4 animate-spin" /> : null}
              <span>{isTf ? "Simpan Transfer" : "Simpan CN"}</span>
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
