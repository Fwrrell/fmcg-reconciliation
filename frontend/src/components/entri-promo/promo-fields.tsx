import { useEffect, useState } from "react";
import { AlertTriangle, Info, PenLine, ReceiptText } from "lucide-react";
import { checkMasterPromoCode } from "@/services/promo";
import { getTaxOptions, type PphRateItem, type TaxOptionPpnType } from "@/services/admin";
import {
  FormItem,
  FormLabel,
  FormMessage,
  Input,
  Select,
  Textarea,
} from "@/components/ui/form";
import {
  LOW_CONFIDENCE_THRESHOLD,
  PPN_TYPE_OPTIONS,
  PROMO_TYPE_OPTIONS,
  computeEstimatedEntryDpp,
  computeTaxBreakdown,
  formatRupiah,
  parseNumericInput,
  sanitizeNumericInput,
} from "@/lib/promo";
import { SourceChip } from "./draft-badges";
import { PromoCodeCombobox } from "./promo-code-combobox";
import type {
  CheckMasterPromoCodeResult,
  MasterPromo,
  PpnType,
  PromoDraft,
  PromoFieldErrors,
  PromoFormField,
  PromoFormValues,
  PromoSource,
  PromoType,
} from "@/types/promo";

export interface PromoFieldsProps {
  values: PromoFormValues;
  meta?: PromoDraft["meta"];
  errors?: PromoFieldErrors;
  divisionId: string;
  onChange: (patch: Partial<PromoFormValues>, source?: PromoSource) => void;
  disabled?: boolean;
  handwrittenCode?: string;
  onMasterResolved?: (promo: MasterPromo | null) => void;
  onCheckResolved?: (result: CheckMasterPromoCodeResult | null) => void;
}

export function PromoFields({
  values,
  meta,
  errors,
  divisionId,
  onChange,
  disabled,
  handwrittenCode,
  onMasterResolved,
  onCheckResolved,
}: PromoFieldsProps) {
  const [checkResult, setCheckResult] = useState<CheckMasterPromoCodeResult | null>(null);
  const [effectivePpnRate, setEffectivePpnRate] = useState<number>(11);
  const [pphRates, setPphRates] = useState<PphRateItem[]>([]);
  const [ppnTypes, setPpnTypes] = useState<TaxOptionPpnType[]>(
    PPN_TYPE_OPTIONS.map((o) => ({
      value: o.value,
      label: o.label,
      is_ppn_included: o.value === "PPN_MASUKAN" || o.value === "PPN_DIRECT",
    })),
  );

  useEffect(() => {
    if (!divisionId) return;
    let cancelled = false;
    void getTaxOptions(divisionId)
      .then((opts) => {
        if (cancelled) return;
        setEffectivePpnRate(opts.effective_ppn_rate);
        setPphRates(opts.pph_rates);
        if (opts.ppn_types?.length) {
          setPpnTypes(opts.ppn_types);
          if (values.ppnType && !opts.ppn_types.some((t) => t.value === values.ppnType)) {
            onChange({ ppnType: "PPN_KELUARAN" }, "master");
          }
        }
        if (!values.pphRateId) {
          const def = opts.pph_rates.find((r) => r.is_default) ?? opts.pph_rates[0];
          if (def) onChange({ pphRateId: def.id }, "master");
        }
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [divisionId]);

  useEffect(() => {
    const code = values.promoCode.trim();
    if (!divisionId || !code) {
      setCheckResult(null);
      onMasterResolved?.(null);
      onCheckResolved?.(null);
      return;
    }

    let cancelled = false;
    const timer = window.setTimeout(async () => {
      try {
        const res = await checkMasterPromoCode(divisionId, code);
        if (!cancelled) {
          const resolved = res.exists ? res : null;
          setCheckResult(resolved);
          onMasterResolved?.(res.exists ? res.promo : null);
          onCheckResolved?.(resolved);
        }
      } catch {
        if (!cancelled) {
          setCheckResult(null);
          onMasterResolved?.(null);
          onCheckResolved?.(null);
        }
      }
    }, 250);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [divisionId, values.promoCode, onMasterResolved, onCheckResolved]);

  const activeMatchedPromo =
    values.promoCode.trim() &&
    checkResult?.promo &&
    checkResult.promo.kode_promo.trim().toLowerCase() === values.promoCode.trim().toLowerCase()
      ? checkResult.promo
      : null;
  const grossAmount = parseNumericInput(values.grossAmount);
  const isOffInvoice = values.promoType === "OFF_INVOICE";
  const selectedPphItem = pphRates.find((r) => r.id === values.pphRateId);
  const pphRate = selectedPphItem?.rate ?? 0;
  const effectivePpnType = isOffInvoice
    ? ""
    : (values.ppnType || "PPN_KELUARAN");
  const breakdown = computeTaxBreakdown(
    grossAmount,
    effectivePpnType,
    effectivePpnRate,
    pphRate,
  );
  // Low confidence is a ring, not a fill: the field keeps reading as a well.
  const warningClassName =
    "ring-1 ring-[var(--status-review-edge)] focus:ring-[var(--status-review-edge)]";

  const warningFor = (field: PromoFormField) => {
    const confidence = meta?.[field]?.confidence;
    const isLow =
      typeof confidence === "number" && confidence < LOW_CONFIDENCE_THRESHOLD;

    return isLow && !errors?.[field] ? warningClassName : undefined;
  };

  const handleSelectMaster = (option: MasterPromo) => {
    const syntheticCheck: CheckMasterPromoCodeResult = {
      exists: true,
      can_add_entri: true,
      promo: option,
    };
    setCheckResult(syntheticCheck);
    onMasterResolved?.(option);
    onCheckResolved?.(syntheticCheck);
    onChange(
      {
        promoCode: option.kode_promo,
        namaPromo: values.namaPromo || option.nama_promo,
        promoType: option.jenis_promo,
      },
      "master",
    );
  };

  const remainingBudget = activeMatchedPromo?.budget_remaining;
  const { dpp: estimatedDppForBudget, isInclusiveTax: isInclusiveForBudget } =
    computeEstimatedEntryDpp({
      amount: grossAmount,
      promoType: values.promoType,
      formPpnType: values.ppnType,
      effectivePpnRate,
      selectedPphRate: selectedPphItem ? selectedPphItem.rate : null,
      matchedPromo: activeMatchedPromo,
    });
  const showEquivalentDppHint = grossAmount > 0 && isInclusiveForBudget;
  const overBudget =
    Boolean(activeMatchedPromo?.is_budget_locked) &&
    remainingBudget != null &&
    activeMatchedPromo?.budget_gross != null &&
    activeMatchedPromo.budget_gross > 0 &&
    estimatedDppForBudget > remainingBudget + 0.01;
  const maxLabel = activeMatchedPromo?.allow_multi_entri
    ? activeMatchedPromo.max_entri == null
      ? "∞"
      : activeMatchedPromo.max_entri
    : 1;
  const entryBlocked = Boolean(activeMatchedPromo && checkResult && !checkResult.can_add_entri);

  return (
    <div className="space-y-4">
      <FormItem>
        <div className="flex items-center justify-between gap-2">
          <FormLabel htmlFor="promo-code" required>
            Kode Promo
          </FormLabel>
          <SourceChip meta={meta?.promoCode} empty={!values.promoCode.trim()} />
        </div>
        <PromoCodeCombobox
          id="promo-code"
          divisionId={divisionId}
          value={values.promoCode}
          onChange={(code) => onChange({ promoCode: code }, "manual")}
          onSelect={handleSelectMaster}
          error={Boolean(errors?.promoCode)}
          disabled={disabled}
          className={warningFor("promoCode")}
        />
        {handwrittenCode && (
          <div className="mt-1.5 inline-flex items-center gap-1.5 rounded-full border border-[var(--status-review-edge)] bg-[var(--status-review-tint)] px-2.5 py-1 text-[10px] font-medium text-[var(--status-review-text)]">
            <PenLine className="h-3 w-3" />
            Tulisan di kwitansi: {handwrittenCode} · hanya petunjuk
          </div>
        )}
        {entryBlocked && checkResult?.block_reason && (
          <div className="mt-1.5 flex items-start gap-2 rounded-lg border border-red-300 bg-red-50/70 px-3 py-2 text-[11px] text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-200">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{checkResult.block_reason}</span>
          </div>
        )}
        {!entryBlocked && activeMatchedPromo && (
          <div className="mt-1.5 flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50/70 px-3 py-2 text-[11px] text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>
              Kode promo <strong>{activeMatchedPromo.kode_promo}</strong> sudah terdaftar (
              <strong>
                {activeMatchedPromo.entri_count ?? 0}/{maxLabel} entri
              </strong>{" "}
              · total {formatRupiah(activeMatchedPromo.entri_active_total ?? 0)}).
              {activeMatchedPromo.is_budget_locked && remainingBudget != null
                ? ` Sisa budget terkunci: ${formatRupiah(remainingBudget)}.`
                : " Nilai program akan bertambah otomatis jika disetujui lanjut."}
            </span>
          </div>
        )}
        {overBudget && (
          <div className="mt-1.5 flex items-start gap-2 rounded-lg border border-red-300 bg-red-50/70 px-3 py-2 text-[11px] text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-200">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>
              Estimasi DPP ({formatRupiah(estimatedDppForBudget)}) dari input{" "}
              {formatRupiah(grossAmount)} melebihi sisa budget DPP{" "}
              {formatRupiah(remainingBudget ?? 0)}. Submit/kurasi akan diblokir.
            </span>
          </div>
        )}
        <FormMessage error={errors?.promoCode} />
      </FormItem>

      <FormItem>
        <div className="flex items-center justify-between gap-2">
          <FormLabel htmlFor="promo-name" required>
            Nama Promo
          </FormLabel>
          <SourceChip meta={meta?.namaPromo} empty={!values.namaPromo.trim()} />
        </div>
        <Input
          id="promo-name"
          value={values.namaPromo}
          disabled={disabled}
          error={Boolean(errors?.namaPromo)}
          className={warningFor("namaPromo")}
          placeholder="Contoh: Klaim Promosi FFI Di Borma Cijerah Group"
          onChange={(event) =>
            onChange({ namaPromo: event.target.value }, "manual")
          }
        />
        <FormMessage error={errors?.namaPromo} />
      </FormItem>

      <div className="grid gap-4 sm:grid-cols-2">
        <FormItem>
          <div className="flex items-center justify-between gap-2">
            <FormLabel htmlFor="promo-type" required>
              Jenis Promo
            </FormLabel>
            <SourceChip meta={meta?.promoType} empty={!values.promoType} />
          </div>
          <Select
            id="promo-type"
            value={values.promoType}
            options={[
              { value: "", label: "Pilih jenis promo", disabled: true },
              ...PROMO_TYPE_OPTIONS,
            ]}
            disabled={disabled}
            error={Boolean(errors?.promoType)}
            className={warningFor("promoType")}
            onChange={(event) =>
              onChange(
                { promoType: event.target.value as PromoType },
                "manual",
              )
            }
          />
          <FormMessage error={errors?.promoType} />
        </FormItem>

        <FormItem>
          <div className="flex items-center justify-between gap-2">
            <FormLabel htmlFor="promo-criteria">Kriteria</FormLabel>
            <SourceChip
              meta={meta?.criteria}
              empty={!values.criteria.trim()}
            />
          </div>
          <Input
            id="promo-criteria"
            value={values.criteria}
            disabled={disabled}
            error={Boolean(errors?.criteria)}
            className={warningFor("criteria")}
            placeholder="Contoh: Rafaksi"
            onChange={(event) =>
              onChange({ criteria: event.target.value }, "manual")
            }
          />
          <FormMessage error={errors?.criteria} />
        </FormItem>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <FormItem>
          <div className="flex items-center justify-between gap-2">
            <FormLabel htmlFor="promo-period">Periode Promo</FormLabel>
            <SourceChip
              meta={meta?.periodeMonth}
              empty={!values.periodeMonth}
            />
          </div>
          <Input
            id="promo-period"
            type="month"
            value={values.periodeMonth}
            disabled={disabled}
            error={Boolean(errors?.periodeMonth)}
            className={warningFor("periodeMonth")}
            onChange={(event) =>
              onChange({ periodeMonth: event.target.value }, "manual")
            }
          />
          <FormMessage error={errors?.periodeMonth} />
        </FormItem>

        <FormItem>
          <div className="flex items-center justify-between gap-2">
            <FormLabel htmlFor="promo-doc">No. Dokumen</FormLabel>
            <SourceChip
              meta={meta?.noDokumen}
              empty={!values.noDokumen.trim()}
            />
          </div>
          <Input
            id="promo-doc"
            value={values.noDokumen}
            disabled={disabled}
            error={Boolean(errors?.noDokumen)}
            className={warningFor("noDokumen")}
            placeholder="Contoh: NO.05/FFI/BRM"
            onChange={(event) =>
              onChange({ noDokumen: event.target.value }, "manual")
            }
          />
          <FormMessage error={errors?.noDokumen} />
        </FormItem>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <FormItem>
          <div className="flex items-center justify-between gap-2">
            <FormLabel htmlFor="promo-outlet">Outlet</FormLabel>
            <SourceChip
              meta={meta?.outletName}
              empty={!values.outletName.trim()}
            />
          </div>
          <Input
            id="promo-outlet"
            value={values.outletName}
            disabled={disabled}
            error={Boolean(errors?.outletName)}
            className={warningFor("outletName")}
            placeholder="Nama outlet / group"
            onChange={(event) =>
              onChange({ outletName: event.target.value }, "manual")
            }
          />
          <FormMessage error={errors?.outletName} />
        </FormItem>

        <FormItem>
          <div className="flex items-center justify-between gap-2">
            <FormLabel htmlFor="promo-gross" required>
              Nominal Bruto
            </FormLabel>
            <SourceChip meta={meta?.grossAmount} empty={grossAmount <= 0} />
          </div>
          <Input
            id="promo-gross"
            inputMode="numeric"
            value={values.grossAmount}
            disabled={disabled}
            error={Boolean(errors?.grossAmount)}
            className={warningFor("grossAmount")}
            placeholder="0"
            leftIcon={
              <span className="text-xs font-medium text-ink-11">Rp</span>
            }
            onChange={(event) =>
              onChange(
                { grossAmount: sanitizeNumericInput(event.target.value) },
                "manual",
              )
            }
          />
          <FormMessage error={errors?.grossAmount} />
          {showEquivalentDppHint && (
            <p className="mt-1 font-mono text-[11px] text-primary-700 dark:text-primary-300">
              Setara DPP: {formatRupiah(estimatedDppForBudget)}
            </p>
          )}
        </FormItem>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl bg-ink-2 p-4 space-y-2">
          <div className="flex items-center justify-between text-xs font-medium text-ink-12">
            <span>Perlakuan PPN</span>
            <span className="font-mono text-[11px] text-ink-10">
              Tarif Divisi: {effectivePpnRate}% (Otomatis)
            </span>
          </div>

          {isOffInvoice ? (
            <div className="rounded-lg border border-amber-300/60 bg-amber-500/10 px-3 py-2 text-xs text-amber-700 dark:text-amber-300">
              Kategori <strong>Off Invoice</strong>: jenis PPN akan ditentukan oleh Admin saat Approval.
            </div>
          ) : (
            <FormItem>
              <FormLabel htmlFor="promo-ppn-type">Jenis PPN</FormLabel>
              <Select
                id="promo-ppn-type"
                value={values.ppnType || "PPN_KELUARAN"}
                options={ppnTypes.map((opt) => ({ value: opt.value, label: opt.label }))}
                disabled={disabled}
                error={Boolean(errors?.ppnType)}
                onChange={(event) =>
                  onChange(
                    { ppnType: event.target.value as PpnType },
                    "manual",
                  )
                }
              />
              <FormMessage error={errors?.ppnType} />
            </FormItem>
          )}
        </div>

        <div className="rounded-xl bg-ink-2 p-4 space-y-2">
          <span className="text-xs font-medium text-ink-12">
            Pajak Penghasilan (PPh)
          </span>
          <FormItem>
            <FormLabel htmlFor="promo-pph-rate">Tarif PPh</FormLabel>
            <Select
              id="promo-pph-rate"
              value={values.pphRateId}
              options={
                pphRates.length > 0
                  ? pphRates.map((r) => ({ value: r.id, label: r.name }))
                  : [{ value: "", label: "Tanpa PPh (0%)" }]
              }
              disabled={disabled}
              error={Boolean(errors?.pphRateId)}
              onChange={(event) =>
                onChange({ pphRateId: event.target.value }, "manual")
              }
            />
            <FormMessage error={errors?.pphRateId} />
          </FormItem>
        </div>
      </div>

      <div className="rounded-xl border border-line bg-panel p-4">
        <div className="flex items-center gap-2 text-xs text-ink-11">
          <ReceiptText className="h-3.5 w-3.5" />
          Ringkasan nilai
        </div>
        <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          <div>
            <dt className="text-[11px] text-ink-10">DPP</dt>
            <dd className="tabular mt-0.5 text-sm font-medium text-ink-12">
              {formatRupiah(breakdown.dpp)}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] text-ink-10">
              {isOffInvoice
                ? "PPN (Menunggu Approval)"
                : effectivePpnType === "PPN_DIRECT"
                  ? "PPN Info (Claim Rp 0)"
                  : effectivePpnType === "TANPA_PPN"
                    ? "PPN (Tanpa PPN / 0%)"
                    : `PPN (${effectivePpnRate}%)`}
            </dt>
            <dd className="tabular mt-0.5 text-sm font-medium text-ink-12">
              {formatRupiah(breakdown.ppnIncludedInfo)}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] text-ink-10">PPh ({pphRate}%)</dt>
            <dd className="tabular mt-0.5 text-sm font-medium text-ink-12">
              {formatRupiah(breakdown.pphAmount)}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] text-ink-10">Nilai Input</dt>
            <dd className="tabular mt-0.5 text-sm font-medium text-ink-12">
              {formatRupiah(grossAmount)}
            </dd>
          </div>
          <div className="col-span-2 sm:col-span-1">
            <dt className="text-[11px] text-ink-10">Estimasi Claim</dt>
            <dd className="tabular mt-0.5 text-sm font-semibold text-ink-12">
              {formatRupiah(breakdown.claimTotal)}
            </dd>
          </div>
        </dl>
      </div>

      <FormItem>
        <FormLabel htmlFor="promo-notes">Catatan</FormLabel>
        <Textarea
          id="promo-notes"
          value={values.notes}
          disabled={disabled}
          placeholder="Catatan tambahan untuk verifikator..."
          onChange={(event) => onChange({ notes: event.target.value })}
        />
      </FormItem>

      <p className="flex items-start gap-1.5 text-[11px] leading-relaxed text-ink-10">
        <Info className="mt-0.5 h-3 w-3 shrink-0" />
        Kode promo yang belum ada di Master Promo akan dibuat otomatis saat
        entri disubmit.
      </p>
    </div>
  );
}
