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
}

export function PromoFields({
  values,
  meta,
  errors,
  divisionId,
  onChange,
  disabled,
  handwrittenCode,
}: PromoFieldsProps) {
  const grossAmount = parseNumericInput(values.grossAmount);
  const taxRate = parseTaxRate(values.taxRate);
  const tax = computeTax(grossAmount, values.useTax, taxRate);
  const warningClassName =
    "border-amber-300 bg-amber-50/40 focus:border-amber-500 focus:ring-amber-500/15";

  const warningFor = (field: PromoFormField) => {
    const confidence = meta?.[field]?.confidence;
    const isLow =
      typeof confidence === "number" && confidence < LOW_CONFIDENCE_THRESHOLD;

    return isLow && !errors?.[field] ? warningClassName : undefined;
  };

  const handleSelectMaster = (option: MasterPromo) => {
    onChange(
      {
        promoCode: option.kode_promo,
        namaPromo: values.namaPromo || option.nama_promo,
        promoType: option.jenis_promo,
      },
      "master",
    );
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
          divisionId={divisionId}
          value={values.promoCode}
          onChange={(code) => onChange({ promoCode: code }, "manual")}
          onSelect={handleSelectMaster}
          error={Boolean(errors?.promoCode)}
          disabled={disabled}
          className={warningFor("promoCode")}
        />
        {handwrittenCode && (
          <div className="mt-1.5 inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-[10px] font-medium text-amber-800">
            <PenLine className="h-3 w-3" />
            Tulisan di kwitansi: {handwrittenCode} · hanya petunjuk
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
              <span className="text-xs font-medium text-slate-500">Rp</span>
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

      <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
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

      <p className="flex items-start gap-1.5 text-[11px] leading-relaxed text-slate-400">
        <Info className="mt-0.5 h-3 w-3 shrink-0" />
        Kode promo yang belum ada di Master Promo akan dibuat otomatis saat
        entri disubmit.
      </p>
    </div>
  );
}
