import { useState } from "react";
import { Loader2, Plus } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { createDivision } from "@/services/admin";
import { getApiErrorMessage } from "@/lib/errors";

export interface CreateDivisionModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess?: () => void;
}

export function CreateDivisionModal({
  open,
  onClose,
  onSuccess,
}: CreateDivisionModalProps) {
  const [code, setCode] = useState("");
  const [label, setLabel] = useState("");
  const [principal, setPrincipal] = useState("");
  const [sortOrder, setSortOrder] = useState<number | string>(99);
  const [isActive, setIsActive] = useState(true);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const resetForm = () => {
    setCode("");
    setLabel("");
    setPrincipal("");
    setSortOrder(99);
    setIsActive(true);
    setError(null);
  };

  const handleClose = () => {
    resetForm();
    onClose();
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();

    const trimmedCode = code.trim().toUpperCase();
    const trimmedLabel = label.trim();

    if (!trimmedCode) {
      setError("Kode divisi wajib diisi.");
      return;
    }
    if (!trimmedLabel) {
      setError("Nama / label divisi wajib diisi.");
      return;
    }

    const parsedSort =
      typeof sortOrder === "number" ? sortOrder : parseInt(String(sortOrder), 10);
    const safeSortOrder = Number.isNaN(parsedSort) ? 99 : parsedSort;

    setSubmitting(true);
    setError(null);

    try {
      await createDivision({
        code: trimmedCode,
        label: trimmedLabel,
        principal: principal.trim() || undefined,
        sort_order: safeSortOrder,
        is_active: isActive,
      });

      onSuccess?.();
      handleClose();
    } catch (err: unknown) {
      setError(getApiErrorMessage(err, "Gagal membuat divisi baru."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <SettleModal
      open={open}
      onClose={handleClose}
      size="md"
      title="Tambah Divisi Baru"
      description="Tambahkan divisi operasional baru beserta principal rekanan dan pengaturan status."
      footer={
        <div className="flex w-full items-center justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={submitting}
            onClick={handleClose}
          >
            Batal
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={submitting}
            onClick={() => void handleSubmit()}
            leftIcon={
              submitting ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <Plus className="size-3.5" />
              )
            }
          >
            {submitting ? "Menyimpan..." : "Simpan Divisi"}
          </Button>
        </div>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-4 pt-1">
        {error && (
          <div
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300"
          >
            {error}
          </div>
        )}

        {/* Kode Divisi */}
        <div>
          <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
            Kode Divisi <span className="text-red-500">*</span>
          </label>
          <Input
            type="text"
            required
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            placeholder="contoh: FFI"
            className="h-9 px-3 text-xs font-mono uppercase dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100"
          />
          <p className="mt-1 text-[11px] text-neutral-400">
            Kode unik divisi (huruf kapital, misalnya FFI, MAYORA, AP).
          </p>
        </div>

        {/* Nama / Label Divisi */}
        <div>
          <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
            Nama Divisi <span className="text-red-500">*</span>
          </label>
          <Input
            type="text"
            required
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="contoh: Frisian Flag Indonesia"
            className="h-9 px-3 text-xs dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100"
          />
        </div>

        {/* Principal Rekanan */}
        <div>
          <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
            Principal Rekanan
          </label>
          <Input
            type="text"
            value={principal}
            onChange={(e) => setPrincipal(e.target.value)}
            placeholder="contoh: PT Frisian Flag Indonesia"
            className="h-9 px-3 text-xs dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100"
          />
        </div>

        {/* Urutan */}
        <div>
          <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
            Urutan
          </label>
          <Input
            type="number"
            min={1}
            value={sortOrder}
            onChange={(e) => setSortOrder(e.target.value)}
            placeholder="99"
            className="h-9 px-3 text-xs dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100"
          />
          <p className="mt-1 text-[11px] text-neutral-400">
            Urutan penampilan di dropdown dan tabel (angka bulat, bawaan: 99).
          </p>
        </div>

        {/* Status Operasional */}
        <div>
          <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
            Status Operasional
          </label>
          <select
            value={isActive ? "true" : "false"}
            onChange={(e) => setIsActive(e.target.value === "true")}
            className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-900 outline-none transition-colors focus:border-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
          >
            <option value="true">Aktif (Operasional)</option>
            <option value="false">Non-aktif (Ditangguhkan)</option>
          </select>
        </div>
      </form>
    </SettleModal>
  );
}
