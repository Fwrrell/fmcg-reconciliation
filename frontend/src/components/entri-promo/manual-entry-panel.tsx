import { useEffect, useMemo, useState } from "react";
import { FileCheck2, Loader2, PenLine } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Form } from "@/components/ui/form";
import { handleEnterKeyNavigation } from "@/lib/form-navigation";
import {
  EMPTY_PROMO_VALUES,
  computeEstimatedEntryDpp,
  formatRupiah,
  parseNumericInput,
} from "@/lib/promo";
import { getTaxOptions, type PphRateItem } from "@/services/admin";
import {
  checkMasterPromoCode,
  createManualEntry,
  getApiErrorMessage,
} from "@/services/promo";
import { ExistingPromoConfirmModal } from "./ExistingPromoConfirmModal";
import { NoticeBanner } from "./draft-badges";
import { PromoFields } from "./promo-fields";
import type {
  CheckMasterPromoCodeResult,
  MasterPromo,
  Notice,
  PromoFormValues,
} from "@/types/promo";

interface ManualEntryPanelProps {
  divisionId: string;
  onSaved: (message: string) => void;
}

export function ManualEntryPanel({ divisionId, onSaved }: ManualEntryPanelProps) {
  const [values, setValues] = useState<PromoFormValues>(EMPTY_PROMO_VALUES);
  const [attempted, setAttempted] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [matchedPromo, setMatchedPromo] = useState<MasterPromo | null>(null);
  const [checkResult, setCheckResult] = useState<CheckMasterPromoCodeResult | null>(null);
  const [confirmPromos, setConfirmPromos] = useState<MasterPromo[]>([]);
  const [pendingSubmitNow, setPendingSubmitNow] = useState(false);
  const [effectivePpnRate, setEffectivePpnRate] = useState<number>(11);
  const [pphRates, setPphRates] = useState<PphRateItem[]>([]);

  useEffect(() => {
    if (!divisionId) return;
    let cancelled = false;
    void getTaxOptions(divisionId)
      .then((opts) => {
        if (cancelled) return;
        setEffectivePpnRate(opts.effective_ppn_rate);
        setPphRates(opts.pph_rates);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [divisionId]);

  const errors = useMemo(() => {
    const next: Partial<
      Record<
        "promoCode" | "promoType" | "namaPromo" | "grossAmount",
        string
      >
    > = {};

    if (!values.promoCode.trim()) next.promoCode = "Kode promo wajib diisi.";
    if (!values.promoType) next.promoType = "Pilih jenis promo.";
    if (!values.namaPromo.trim()) next.namaPromo = "Nama promo wajib diisi.";
    if (parseNumericInput(values.grossAmount) <= 0) {
      next.grossAmount = "Nominal harus lebih dari 0.";
    }

    return next;
  }, [values]);

  const visibleErrors = attempted ? errors : {};
  const isValid = Object.keys(errors).length === 0;

  const handleChange = (patch: Partial<PromoFormValues>) => {
    setValues((current) => ({ ...current, ...patch }));
    setNotice(null);
  };

  const executeSubmit = async (submitNow: boolean, confirmExistingPromo: boolean) => {
    setSubmitting(true);

    try {
      await createManualEntry({
        division_id: divisionId,
        jenis_promo: values.promoType as string,
        kode_promo: values.promoCode.trim(),
        nama_promo: values.namaPromo.trim(),
        periode_type: "MONTH",
        periode_month: values.periodeMonth || null,
        nominal: parseNumericInput(values.grossAmount),
        outlet_name: values.outletName.trim() || null,
        no_dokumen: values.noDokumen.trim() || null,
        kriteria: values.criteria.trim() || null,
        ppn_type:
          values.promoType === "OFF_INVOICE"
            ? null
            : (values.ppnType || "PPN_KELUARAN"),
        pph_rate_id: values.pphRateId || null,
        submit_now: submitNow,
        confirm_existing_promo: confirmExistingPromo,
      });

      setConfirmPromos([]);
      setSubmitted(true);
      const msg = submitNow
        ? "Entri manual berhasil diajukan ke antrean approval validator."
        : "Entri manual berhasil disimpan sebagai draf.";
      setNotice({
        tone: "success",
        message: msg,
      });
      onSaved(msg);
    } catch (error) {
      setNotice({ tone: "warning", message: getApiErrorMessage(error) });
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = async (submitNow = false) => {
    setAttempted(true);
    setNotice(null);

    if (!isValid) {
      setNotice({
        tone: "warning",
        message: "Lengkapi field yang ditandai sebelum menyimpan entri.",
      });
      return;
    }

    if (!divisionId) {
      setNotice({ tone: "warning", message: "Pilih divisi terlebih dahulu." });
      return;
    }

    const reqNominal = parseNumericInput(values.grossAmount);
    if (
      matchedPromo?.is_budget_locked &&
      matchedPromo?.budget_gross != null &&
      matchedPromo.budget_gross > 0 &&
      matchedPromo.budget_remaining != null
    ) {
      const selectedPphItem = pphRates.find((r) => r.id === values.pphRateId);
      const { dpp: requestedDpp } = computeEstimatedEntryDpp({
        amount: reqNominal,
        promoType: values.promoType,
        formPpnType: values.ppnType,
        effectivePpnRate,
        selectedPphRate: selectedPphItem ? selectedPphItem.rate : null,
        matchedPromo,
      });

      if (requestedDpp > matchedPromo.budget_remaining + 0.01) {
        setNotice({
          tone: "warning",
          message: `Estimasi DPP entri (${formatRupiah(requestedDpp)}) dari input ${formatRupiah(reqNominal)} melebihi sisa budget DPP promo ${matchedPromo.kode_promo} (${formatRupiah(matchedPromo.budget_remaining)}).`,
        });
        return;
      }
    }

    // Re-check latest Master Promo state before submitting
    let latestCheck = checkResult;
    try {
      latestCheck = await checkMasterPromoCode(divisionId, values.promoCode.trim());
      setCheckResult(latestCheck.exists ? latestCheck : null);
    } catch {
      // Fallback to debounced checkResult
    }

    if (latestCheck?.exists) {
      if (!latestCheck.can_add_entri) {
        setNotice({
          tone: "warning",
          message:
            latestCheck.block_reason ||
            `Program ${values.promoCode.trim()} sudah mencapai batas entri.`,
        });
        return;
      }
      if (latestCheck.promo) {
        setPendingSubmitNow(submitNow);
        setConfirmPromos([latestCheck.promo]);
        return;
      }
    }

    await executeSubmit(submitNow, false);
  };

  const handleReset = () => {
    setValues(EMPTY_PROMO_VALUES);
    setAttempted(false);
    setSubmitted(false);
    setNotice(null);
  };

  return (
    <div className="mx-auto max-w-3xl">
      <NoticeBanner notice={notice} />

      <div className="mb-4 flex items-center gap-3 rounded-xl border border-line bg-panel p-4">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-ink-12 text-ink-1">
          <PenLine className="h-4 w-4" />
        </div>
        <div className="min-w-0">
          <p className="text-sm text-ink-12">Input Manual</p>
          <p className="mt-0.5 text-xs text-ink-11">
            Untuk dokumen yang tidak terbaca AI. Tetap masuk antrean persetujuan.
          </p>
        </div>
      </div>

      <Form
        onSubmit={(event) => {
          event.preventDefault();
          void handleSubmit();
        }}
        onKeyDown={handleEnterKeyNavigation}
      >
        {submitted && (
          <div className="mb-4 rounded-lg bg-[var(--status-approved-tint)] p-3">
            <p className="flex items-center gap-1.5 text-xs text-[var(--status-approved-text)]">
              <FileCheck2 className="h-3.5 w-3.5" />
              Entri manual berhasil disimpan
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-[var(--status-approved-text)]">
              {values.promoCode} ·{" "}
              <span className="tabular">
                {formatRupiah(parseNumericInput(values.grossAmount))}
              </span>{" "}
              · status SUBMITTED. Data sudah masuk ke halaman Monitoring.
            </p>
          </div>
        )}

        <PromoFields
          values={values}
          errors={visibleErrors}
          divisionId={divisionId}
          onChange={handleChange}
          onMasterResolved={setMatchedPromo}
          onCheckResolved={setCheckResult}
          disabled={submitted || submitting}
        />

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-panel px-4 py-3">
          <p className="text-[11px] text-ink-11">
            {submitted
              ? "Entri tersimpan. Tekan “Entri Baru” untuk menambah lagi."
              : "Kode promo baru otomatis dibuatkan Master Promo dari entri ini."}
          </p>

          <div className="flex items-center gap-2">
            {submitted ? (
              <Button type="button" size="sm" variant="outline" onClick={handleReset}>
                Entri Baru
              </Button>
            ) : (
              <>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={handleReset}
                  disabled={submitting}
                >
                  Reset
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={submitting}
                  onClick={() => void handleSubmit(false)}
                >
                  Simpan Draf
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="primary"
                  disabled={submitting}
                  onClick={() => void handleSubmit(true)}
                  leftIcon={
                    submitting ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <FileCheck2 className="h-3.5 w-3.5" />
                    )
                  }
                >
                  {submitting ? "Memproses…" : "Ajukan Sekarang"}
                </Button>
              </>
            )}
          </div>
        </div>
      </Form>

      <ExistingPromoConfirmModal
        open={confirmPromos.length > 0}
        promos={confirmPromos}
        submitting={submitting}
        onCancel={() => setConfirmPromos([])}
        onConfirm={() => void executeSubmit(pendingSubmitNow, true)}
      />
    </div>
  );
}
