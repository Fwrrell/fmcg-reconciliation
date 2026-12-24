import { useEffect, useState } from "react";
import { Loader2, Save } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Button } from "@/components/ui/button";
import { updateDivision, type DivisionItem } from "@/services/admin";

export interface EditDivisionModalProps {
  open: boolean;
  division: DivisionItem | null;
  onClose: () => void;
  onSuccess?: () => void;
}

export function EditDivisionModal({
  open,
  division,
  onClose,
  onSuccess,
}: EditDivisionModalProps) {
  const [label, setLabel] = useState("");
  const [principal, setPrincipal] = useState("");
  const [isActive, setIsActive] = useState(true);
  const [ppnOverride, setPpnOverride] = useState("");

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !division) return;
    setLabel(division.label || "");
    setPrincipal(division.principal || "");
    setIsActive(Boolean(division.is_active));
    setPpnOverride(
      division.ppn_rate_override != null ? String(division.ppn_rate_override) : ""
    );
    setError(null);
  }, [open, division]);

  const handleClose = () => {
    setError(null);
    onClose();
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!division) return;

    if (!label.trim()) {
      setError("Nama / label divisi wajib diisi.");
      return;
    }

    const trimmedOverride = ppnOverride.trim();
    let parsedOverride: number | null = null;
    if (trimmedOverride !== "") {
      parsedOverride = Number(trimmedOverride);
      if (!Number.isFinite(parsedOverride) || parsedOverride < 0 || parsedOverride > 100) {
        setError("Override tarif PPN harus antara 0% dan 100%.");
        return;
      }
    }

    setSaving(true);
    setError(null);

    try {
      await updateDivision(division.id, {
        label: label.trim(),
        principal: principal.trim() || undefined,
        is_active: isActive,
        ppn_rate_override: parsedOverride,
      });

      onSuccess?.();
      handleClose();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Gagal menyimpan perubahan divisi.";
      setError(msg);
    } finally {
      setSaving(false);
    }
  };

  return (
    <SettleModal
      open={open}
      onClose={handleClose}
      size="md"
      title={`Edit Divisi: ${division?.code || ""}`}
      description="Perbarui informasi nama divisi, prinsipal rekanan, atau status operasional."
      footer={
        <div className="flex w-full items-center justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={saving}
            onClick={handleClose}
          >
            Batal
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={saving}
            onClick={() => void handleSubmit()}
            leftIcon={
              saving ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <Save className="size-3.5" />
              )
            }
          >
            {saving ? "Menyimpan..." : "Simpan Perubahan"}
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

        {/* Kode Divisi (Readonly) */}
        <div>
          <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
            Kode Divisi
          </label>
          <input
            type="text"
            readOnly
            value={division?.code || ""}
            className="h-9 w-full rounded-lg border border-neutral-200 bg-neutral-100 px-3 font-mono text-xs text-neutral-600 outline-none dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-400 cursor-not-allowed"
          />
          <p className="mt-1 text-[11px] text-neutral-400">
            Kode divisi merupakan pengidentifikasi sistem dan tidak dapat diubah.
          </p>
        </div>

        {/* Nama / Label Divisi */}
        <div>
          <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
            Nama Divisi <span className="text-red-500">*</span>
          </label>
          <input
            type="text"
            required
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="contoh: Frisian Flag Indonesia"
            className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-900 outline-none transition-colors focus:border-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
          />
        </div>

        {/* Principal Rekanan */}
        <div>
          <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
            Principal Rekanan
          </label>
          <input
            type="text"
            value={principal}
            onChange={(e) => setPrincipal(e.target.value)}
            placeholder="contoh: PT Frisian Flag Indonesia"
            className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-900 outline-none transition-colors focus:border-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
          />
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

        {/* Override Tarif PPN */}
        <div>
          <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
            Override Tarif PPN (%)
          </label>
          <input
            type="number"
            min="0"
            max="100"
            step="0.01"
            value={ppnOverride}
            onChange={(e) => setPpnOverride(e.target.value)}
            placeholder="Kosongkan untuk ikut tarif global"
            className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-900 outline-none transition-colors focus:border-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
          />
          <p className="mt-1 text-[11px] text-neutral-400">
            Tarif efektif saat ini: {division?.effective_ppn_rate ?? 11}%. Kosongkan untuk mengikuti pengaturan PPN global.
          </p>
        </div>
      </form>
    </SettleModal>
  );
}
