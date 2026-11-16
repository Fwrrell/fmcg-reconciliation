import { useMemo, useState } from "react";
import { FileCheck2, Loader2, PenLine } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Form } from "@/components/ui/form";
import {
  EMPTY_PROMO_VALUES,
  formatRupiah,
  parseNumericInput,
  parseTaxRate,
} from "@/lib/promo";
import { createManualEntry, getApiErrorMessage } from "@/services/promo";
import { NoticeBanner } from "./draft-badges";
import { PromoFields } from "./promo-fields";
import type { Notice, PromoFormValues } from "@/types/promo";

interface ManualEntryPanelProps {
  divisionId: string;
  onSaved: (message: string) => void;
}

export function ManualEntryPanel({
  divisionId,
  onSaved,
}: ManualEntryPanelProps) {
  const [values, setValues] = useState<PromoFormValues>(EMPTY_PROMO_VALUES);
  const [attempted, setAttempted] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);

  const errors = useMemo(() => {
    const next: Partial<
      Record<
        "promoCode" | "promoType" | "namaPromo" | "grossAmount" | "taxRate",
        string
      >
    > = {};

    if (!values.promoCode.trim()) next.promoCode = "Kode promo wajib diisi.";
    if (!values.promoType) next.promoType = "Pilih jenis promo.";
    if (!values.namaPromo.trim()) next.namaPromo = "Nama promo wajib diisi.";
    if (parseNumericInput(values.grossAmount) <= 0) {
      next.grossAmount = "Nominal harus lebih dari 0.";
    }
    if (values.useTax) {
      const rate = parseTaxRate(values.taxRate);
      if (rate <= 0 || rate > 100) {
        next.taxRate = "Tarif PPN harus antara 1 dan 100.";
      }
    }

    return next;
  }, [values]);

  const visibleErrors = attempted ? errors : {};
  const isValid = Object.keys(errors).length === 0;

  const handleChange = (patch: Partial<PromoFormValues>) => {
    setValues((current) => ({ ...current, ...patch }));
    setNotice(null);
  };

  const handleSubmit = async () => {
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
        is_ppn_included: values.useTax,
      });

      setSubmitted(true);
      setNotice({
        tone: "success",
        message: "Entri manual tersimpan dan masuk ke monitoring.",
      });
      onSaved("Entri manual tersimpan dan masuk ke monitoring.");
    } catch (error) {
      setNotice({ tone: "warning", message: getApiErrorMessage(error) });
    } finally {
      setSubmitting(false);
    }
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

      <div className="mb-4 flex items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-900 text-white">
          <PenLine className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <p className="text-sm font-semibold text-slate-900">Input Manual</p>
        </div>
      </div>

      <Form
        onSubmit={(event) => {
          event.preventDefault();
          void handleSubmit();
        }}
      >
        {submitted && (
          <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-emerald-800">
              <FileCheck2 className="h-3.5 w-3.5" />
              Entri manual berhasil disimpan
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-emerald-700">
              {values.promoCode} · {formatRupiah(parseNumericInput(values.grossAmount))} ·
              status SUBMITTED. Data sudah masuk ke halaman Monitoring.
            </p>
          </div>
        )}

        <PromoFields
          values={values}
          errors={visibleErrors}
          divisionId={divisionId}
          onChange={handleChange}
          disabled={submitted || submitting}
        />

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3">
          <p className="text-[11px] text-slate-500">
            {submitted
              ? "Entri tersimpan. Tekan “Entri Baru” untuk menambah lagi."
              : "Kode promo yang sudah ada akan dipakai ulang."}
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
                  variant="outline"
                  onClick={handleReset}
                  disabled={submitting}
                >
                  Reset
                </Button>
                <Button
                  type="submit"
                  size="sm"
                  variant="primary"
                  disabled={submitting}
                  leftIcon={
                    submitting ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <FileCheck2 className="h-3.5 w-3.5" />
                    )
                  }
                >
                  {submitting ? "Menyimpan..." : "Simpan Entri"}
                </Button>
              </>
            )}
          </div>
        </div>
      </Form>
    </div>
  );
}
