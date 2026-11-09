import { Info, PenLine, ReceiptText } from "lucide-react";
import {
  FormItem,
  FormLabel,
  FormMessage,
  Input,
  Select,
  Switch,
  Textarea,
} from "@/components/ui/form";
import { cn } from "@/lib/utils";
import {
  LOW_CONFIDENCE_THRESHOLD,
  PROMO_TYPE_OPTIONS,
  computeTax,
  formatRupiah,
  isExistingPromoCode,
  parseNumericInput,
  parseTaxRate,
  sanitizeNumericInput,
  sanitizeTaxRate,
} from "@/lib/promo";
import { SourceChip } from "./draft-badges";
import { PromoCodeCombobox } from "./promo-code-combobox";
import type {
  MasterPromo,
  PromoDraft,
  PromoFieldErrors,
  PromoFormField,
  PromoFormValues,
  PromoType,
} from "@/types/promo";

const masterPromoFields: PromoFormField[] = [
  "promoCode",
  "criteria",
  "promoType",
];

export interface PromoFieldsProps {
  values: PromoFormValues;
  meta?: PromoDraft["meta"];
  errors?: PromoFieldErrors;
  onChange: (
    patch: Partial<PromoFormValues>,
    manualFields?: PromoFormField[],
  ) => void;
  disabled?: boolean;
  handwrittenCode?: string;
  allowCreateCode?: boolean;
}

export function PromoFields({
  values,
  meta,
  errors,
  onChange,
  disabled,
  handwrittenCode,
  allowCreateCode = false,
}: PromoFieldsProps) {
  const grossAmount = parseNumericInput(values.grossAmount);
  const taxRate = parseTaxRate(values.taxRate);
  const tax = computeTax(grossAmount, values.useTax, taxRate);
  const isNewCode =
    values.promoCode.trim().length > 0 &&
    !isExistingPromoCode(values.promoCode);
  const warningClassName =
    "border-amber-300 bg-amber-50/40 focus:border-amber-500 focus:ring-amber-500/15";

  const warningFor = (field: PromoFormField) => {
    const confidence = meta?.[field]?.confidence;
    const isLow =
      typeof confidence === "number" &&
      confidence < LOW_CONFIDENCE_THRESHOLD;

    return isLow && !errors?.[field] ? warningClassName : undefined;
  };

  const handleCodeChange = (code: string, option?: MasterPromo) => {
    if (option) {
      onChange(
        {
          promoCode: option.code,
          criteria: option.criteria,
          promoType: option.promoType,
        },
        masterPromoFields,
      );
      return;
    }

    onChange({ promoCode: code }, ["promoCode"]);
  };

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
          value={values.promoCode}
          onChange={handleCodeChange}
          error={Boolean(errors?.promoCode)}
          disabled={disabled}
          allowCreate={allowCreateCode}
          className={warningFor("promoCode")}
        />
        {handwrittenCode && (
          <div className="mt-1.5 inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-[10px] font-medium text-amber-800">
            <PenLine className="h-3 w-3" />
            Tulisan di kwitansi: {handwrittenCode} · hanya petunjuk
          </div>
        )}
        {isNewCode && (
          <div className="mt-1.5 flex items-start gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-2 text-[11px] text-amber-800">
            <Info className="mt-0.5 h-3 w-3 shrink-0" />
            <span>
              Kode ini belum ada di Master Promo. Entri akan membuat kode baru
              saat disimpan.
            </span>
          </div>
        )}

        <FormMessage error={errors?.promoCode} />
      </FormItem>

      <div className="grid gap-4 sm:grid-cols-2">
        <FormItem>
          <div className="flex items-center justify-between gap-2">
            <FormLabel htmlFor="promo-criteria" required>
              Kriteria
            </FormLabel>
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
              onChange({ criteria: event.target.value }, ["criteria"])
            }
          />
          <FormMessage error={errors?.criteria} />
        </FormItem>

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
                ["promoType"],
              )
            }
          />
          <FormMessage error={errors?.promoType} />
        </FormItem>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <FormItem>
          <div className="flex items-center justify-between gap-2">
            <FormLabel htmlFor="promo-gross" required>
              Nominal Bruto
            </FormLabel>
            <SourceChip
              meta={meta?.grossAmount}
              empty={grossAmount <= 0}
            />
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
              <span className="text-xs font-medium text-slate-500">Rp</span>
            }
            onChange={(event) =>
              onChange(
                { grossAmount: sanitizeNumericInput(event.target.value) },
                ["grossAmount"],
              )
            }
          />
          <FormMessage error={errors?.grossAmount} />
        </FormItem>

        <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
          <Switch
            checked={values.useTax}
            disabled={disabled}
            label="PPN"
            onChange={(checked) => onChange({ useTax: checked })}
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
                  <span className="text-xs font-medium text-slate-500">%</span>
                }
                onChange={(event) =>
                  onChange({ taxRate: sanitizeTaxRate(event.target.value) })
                }
              />
              <FormMessage error={errors?.taxRate} />
            </FormItem>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <div className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wider text-slate-500">
          <ReceiptText className="h-3.5 w-3.5" />
          Ringkasan nilai
        </div>
        <dl
          className={cn(
            "mt-3 grid gap-3",
            values.useTax ? "sm:grid-cols-3" : "sm:grid-cols-2",
          )}
        >
          <div>
            <dt className="text-[11px] text-slate-500">DPP</dt>
            <dd className="mt-0.5 text-sm font-semibold text-slate-900">
              {formatRupiah(tax.dpp)}
            </dd>
          </div>
          {values.useTax && (
            <div>
              <dt className="text-[11px] text-slate-500">
                PPN ({tax.rate}%)
              </dt>
              <dd className="mt-0.5 text-sm font-semibold text-slate-900">
                {formatRupiah(tax.taxAmount)}
              </dd>
            </div>
          )}
          <div>
            <dt className="text-[11px] text-slate-500">Bruto</dt>
            <dd className="mt-0.5 text-sm font-semibold text-slate-900">
              {formatRupiah(grossAmount)}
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
    </div>
  );
}
