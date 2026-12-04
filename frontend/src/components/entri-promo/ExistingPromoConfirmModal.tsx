import { AlertTriangle, Loader2 } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Button } from "@/components/ui/button";
import type { MasterPromo } from "@/types/promo";

interface ExistingPromoConfirmModalProps {
  open: boolean;
  promos: MasterPromo[];
  submitting?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export function ExistingPromoConfirmModal({
  open,
  promos,
  submitting = false,
  onCancel,
  onConfirm,
}: ExistingPromoConfirmModalProps) {
  return (
    <SettleModal
      open={open}
      onClose={() => {
        if (!submitting) onCancel();
      }}
      title="Konfirmasi Kode Promo Sudah Terdaftar"
      description="Kode promo berikut sudah ada di Master Promo. Pastikan entri ini memang pembayaran/kwitansi lanjutan untuk program yang sama."
      size="md"
      closeOnBackdrop={!submitting}
      footer={
        <div className="flex w-full items-center justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={submitting}
            onClick={onCancel}
          >
            Batal
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={submitting}
            onClick={onConfirm}
            className="whitespace-nowrap"
          >
            {submitting ? (
              <>
                <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                Memproses…
              </>
            ) : (
              "Ya, Tetap Masukkan"
            )}
          </Button>
        </div>
      }
    >
      <div className="space-y-3 py-1 text-xs text-ink-11 leading-relaxed">
        <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50/80 p-3 text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            Entri akan digabungkan ke Master Promo yang sudah ada. Jika seharusnya menjadi program terpisah, klik <strong>Batal</strong> dan gunakan kode promo berbeda.
          </span>
        </div>

        <div className="space-y-2">
          {promos.map((promo) => {
            const maxLabel = promo.allow_multi_entri
              ? promo.max_entri == null
                ? "∞"
                : promo.max_entri
              : 1;
            return (
              <div
                key={promo.id}
                className="rounded-lg border border-line bg-ink-2/50 p-2.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-ink-12">
                    {promo.kode_promo}
                  </span>
                  <span className="rounded border border-line bg-panel px-2 py-0.5 text-[10px] font-medium text-ink-11">
                    Entri: {promo.entri_count ?? 0}/{maxLabel}
                  </span>
                </div>
                <p className="mt-0.5 truncate text-[11px] text-ink-10">
                  {promo.nama_promo} · {promo.jenis_promo.replaceAll("_", " ")}
                </p>
                <p className="mt-0.5 text-[10px] text-ink-9">
                  {promo.is_budget_locked && promo.budget_remaining != null
                    ? `Plafon Tetap — Sisa budget Rp ${promo.budget_remaining.toLocaleString("id-ID")}`
                    : "Nilai program akan bertambah otomatis mengikuti entri aktif."}
                </p>
              </div>
            );
          })}
        </div>
      </div>
    </SettleModal>
  );
}
