import { useEffect, useState } from "react";
import { AlertTriangle, Info, PenLine, ReceiptText } from "lucide-react";
import { checkMasterPromoCode } from "@/services/promo";
import {
  FormItem,
  FormLabel,
  FormMessage,
  Input,
  Select,
  Switch,
  Textarea,
} from "@/components/ui/form";
import {
  LOW_CONFIDENCE_THRESHOLD,
  PROMO_TYPE_OPTIONS,
  computeTax,
  formatRupiah,
  parseNumericInput,
  parseTaxRate,
  sanitizeNumericInput,
  sanitizeTaxRate,
} from "@/lib/promo";
import { SourceChip } from "./draft-badges";
import { PromoCodeCombobox } from "./promo-code-combobox";
import type {
  CheckMasterPromoCodeResult,
  MasterPromo,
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
  const taxRate = parseTaxRate(values.taxRate);
  const tax = computeTax(grossAmount, values.useTax, taxRate);

  const pphAmountNum =
    values.pphAmount.trim() !== "" ? parseNumericInput(values.pphAmount) : 0;
  const ppnAmount = values.useTax ? tax.taxAmount : 0;
  const netto = tax.dpp + ppnAmount - pphAmountNum;

  const handlePphAmountChange = (raw: string) => {
    onChange({ pphAmount: sanitizeNumericInput(raw) }, "manual");
  };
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
  const overBudget =
    Boolean(activeMatchedPromo?.is_budget_locked) &&
    remainingBudget != null &&
    activeMatchedPromo?.budget_gross != null &&
    activeMatchedPromo.budget_gross > 0 &&
    grossAmount > remainingBudget + 0.01;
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
                ? ` Sisa plafon terkunci: ${formatRupiah(remainingBudget)}.`
                : " Nilai program akan bertambah otomatis jika disetujui lanjut."}
            </span>
          </div>
        )}
        {overBudget && (
          <div className="mt-1.5 flex items-start gap-2 rounded-lg border border-red-300 bg-red-50/70 px-3 py-2 text-[11px] text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-200">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>
              Nominal ({formatRupiah(grossAmount)}) melebihi sisa plafon budget{" "}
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
        </FormItem>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl bg-ink-2 p-4">
          <Switch
            checked={values.useTax}
            disabled={disabled}
            label="Nominal sudah termasuk PPN"
            onChange={(checked) => onChange({ useTax: checked }, "manual")}
          />

          {values.useTax && (
            <FormItem className="mt-3">
              <FormLabel htmlFor="promo-tax-rate" required>
                Tarif PPN
              </FormLabel>
              <Input
                id="promo-tax-rate"
                inputMode="decimal"
                value={values.taxRate}
                disabled={disabled}
                error={Boolean(errors?.taxRate)}
                placeholder="11"
                rightIcon={
                  <span className="text-xs font-medium text-ink-11">%</span>
                }
                onChange={(event) =>
                  onChange(
                    { taxRate: sanitizeTaxRate(event.target.value) },
                    "manual",
                  )
                }
              />
              <FormMessage error={errors?.taxRate} />
            </FormItem>
          )}
        </div>

        <div className="rounded-xl bg-ink-2 p-4 space-y-3">
          <span className="text-xs font-medium text-ink-12">
            Pajak Penghasilan (PPh)
          </span>
          <FormItem>
            <FormLabel htmlFor="promo-pph-amount" required>
              Nominal PPh (Rp) — isi 0 jika tidak ada
            </FormLabel>
            <Input
              id="promo-pph-amount"
              inputMode="numeric"
              value={values.pphAmount}
              disabled={disabled}
              placeholder="0"
              leftIcon={
                <span className="text-xs font-medium text-ink-11">Rp</span>
              }
              onChange={(event) => handlePphAmountChange(event.target.value)}
            />
            <FormMessage error={errors?.pphAmount} />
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
              {formatRupiah(tax.dpp)}
            </dd>
          </div>
          {values.useTax && (
            <div>
              <dt className="text-[11px] text-ink-10">PPN ({tax.rate}%)</dt>
              <dd className="tabular mt-0.5 text-sm font-medium text-ink-12">
                {formatRupiah(tax.taxAmount)}
              </dd>
            </div>
          )}
          <div>
            <dt className="text-[11px] text-ink-10">PPh (Manual)</dt>
            <dd className="tabular mt-0.5 text-sm font-medium text-ink-12">
              {formatRupiah(pphAmountNum)}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] text-ink-10">Bruto</dt>
            <dd className="tabular mt-0.5 text-sm font-medium text-ink-12">
              {formatRupiah(grossAmount)}
            </dd>
          </div>
          <div className="col-span-2 sm:col-span-1">
            <dt className="text-[11px] text-ink-10">Netto (DPP + PPN - PPh)</dt>
            <dd className="tabular mt-0.5 text-sm font-semibold text-ink-12">
              {formatRupiah(netto)}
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
