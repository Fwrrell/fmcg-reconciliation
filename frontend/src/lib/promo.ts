import { PPN_TYPE_LABEL, PPN_TYPE_OPTIONS, PROMO_TYPES } from "@/types/promo";
import type {
  DraftStatus,
  FieldMeta,
  IntakeDraftPayload,
  MasterPromo,
  PpnType,
  PromoDraft,
  PromoFormField,
  PromoFormValues,
  PromoSource,
  Provenance,
} from "@/types/promo";

export { PPN_TYPE_LABEL, PPN_TYPE_OPTIONS };

export const MAX_FILE_SIZE = 20 * 1024 * 1024;
export const MAX_BULK_FILES = 200;
export const MAX_PDF_PAGES = 10;
export const LOW_CONFIDENCE_THRESHOLD = 0.75;
export const ACCEPTED_FILE_TYPES = ".pdf,.jpg,.jpeg,.png,.webp";

export const PROMO_TYPE_OPTIONS = PROMO_TYPES.map((type) => ({
  value: type.value,
  label: type.label,
}));

export const EMPTY_PROMO_VALUES: PromoFormValues = {
  promoCode: "",
  criteria: "",
  promoType: "",
  namaPromo: "",
  periodeMonth: "",
  outletName: "",
  noDokumen: "",
  grossAmount: "",
  ppnType: "PPN_KELUARAN",
  pphRateId: "",
  notes: "",
};

export function formatFileSize(bytes: number) {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";

  const units = ["B", "KB", "MB", "GB"];
  const exponent = Math.min(
    Math.floor(Math.log(bytes) / Math.log(1024)),
    units.length - 1,
  );
  const value = bytes / Math.pow(1024, exponent);

  return `${value.toFixed(value >= 10 || exponent === 0 ? 0 : 1)} ${units[exponent]}`;
}

export function formatConfidence(confidence: number | null) {
  if (confidence === null) return null;
  return `${Math.round(confidence * 100)}%`;
}

export function formatRupiah(value: number) {
  return new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(Number.isFinite(value) ? value : 0);
}

export function sanitizeNumericInput(value: string) {
  return value.replace(/\D/g, "").slice(0, 15);
}

export function parseNumericInput(value: string) {
  const digits = sanitizeNumericInput(value);
  return digits ? Number(digits) : 0;
}

export function sanitizeTaxRate(value: string) {
  const cleaned = value.replace(/[^\d.,]/g, "").replace(",", ".");
  const [whole = "", ...decimalParts] = cleaned.split(".");

  return decimalParts.length > 0
    ? `${whole}.${decimalParts.join("").slice(0, 2)}`
    : whole;
}

export function parseTaxRate(value: string) {
  const rate = Number(sanitizeTaxRate(value));
  return Number.isFinite(rate) ? rate : 0;
}

export function roundMoney2(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

export interface TaxBreakdownPreview {
  dpp: number;
  ppnIncludedInfo: number;
  ppnClaim: number;
  pphAmount: number;
  budgetGross: number;
  claimTotal: number;
}

export function isPpnInclusiveType(ppnType: PpnType | "" | null | undefined): boolean {
  return ppnType === "PPN_MASUKAN" || ppnType === "PPN_DIRECT";
}

export function computeTaxBreakdown(
  amount: number,
  ppnType: PpnType | "" | null | undefined,
  ppnRate: number,
  pphRate: number,
): TaxBreakdownPreview {
  const amt = Number.isFinite(amount) && amount > 0 ? roundMoney2(amount) : 0;
  const rPpn = Number.isFinite(ppnRate) && ppnRate >= 0 ? ppnRate : 0;
  const rPph = Number.isFinite(pphRate) && pphRate >= 0 ? pphRate : 0;

  if (!ppnType || ppnType === "TANPA_PPN" || amt <= 0) {
    const pph = roundMoney2((amt * rPph) / 100);
    return {
      dpp: amt,
      ppnIncludedInfo: 0,
      ppnClaim: 0,
      pphAmount: pph,
      budgetGross: amt,
      claimTotal: roundMoney2(amt - pph),
    };
  }

  if (ppnType === "PPN_KELUARAN" || ppnType === "PPN_MASUKAN_SELL_OUT_FFI") {
    const dpp = amt;
    const ppn = roundMoney2((dpp * rPpn) / 100);
    const pph = roundMoney2((dpp * rPph) / 100);
    return {
      dpp,
      ppnIncludedInfo: ppn,
      ppnClaim: ppn,
      pphAmount: pph,
      budgetGross: roundMoney2(dpp + ppn),
      claimTotal: roundMoney2(dpp + ppn - pph),
    };
  }

  const divisor = 1 + rPpn / 100;
  const dpp = divisor > 0 ? roundMoney2(amt / divisor) : amt;
  const ppnInfo = roundMoney2(amt - dpp);
  const pph = roundMoney2((dpp * rPph) / 100);

  if (ppnType === "PPN_DIRECT") {
    return {
      dpp,
      ppnIncludedInfo: ppnInfo,
      ppnClaim: 0,
      pphAmount: pph,
      budgetGross: amt,
      claimTotal: roundMoney2(amt - pph),
    };
  }

  return {
    dpp,
    ppnIncludedInfo: ppnInfo,
    ppnClaim: ppnInfo,
    pphAmount: pph,
    budgetGross: amt,
    claimTotal: roundMoney2(dpp + ppnInfo - pph),
  };
}

export function computeTaxFromDpp(
  dppAmount: number,
  ppnType: PpnType | "" | null | undefined,
  ppnRate: number,
  pphRate: number,
): TaxBreakdownPreview {
  const dpp = Number.isFinite(dppAmount) && dppAmount > 0 ? roundMoney2(dppAmount) : 0;
  const rPpn = Number.isFinite(ppnRate) && ppnRate >= 0 ? ppnRate : 0;
  const rPph = Number.isFinite(pphRate) && pphRate >= 0 ? pphRate : 0;

  if (!ppnType || ppnType === "TANPA_PPN" || dpp <= 0) {
    const pph = roundMoney2((dpp * rPph) / 100);
    return {
      dpp,
      ppnIncludedInfo: 0,
      ppnClaim: 0,
      pphAmount: pph,
      budgetGross: dpp,
      claimTotal: roundMoney2(dpp - pph),
    };
  }

  const ppnInfo = roundMoney2((dpp * rPpn) / 100);
  const pph = roundMoney2((dpp * rPph) / 100);
  const budgetGross = roundMoney2(dpp + ppnInfo);
  const claimTotal = roundMoney2(budgetGross - pph);

  return {
    dpp,
    ppnIncludedInfo: ppnInfo,
    ppnClaim: ppnType === "PPN_DIRECT" ? 0 : ppnInfo,
    pphAmount: pph,
    budgetGross,
    claimTotal,
  };
}

export function computeEstimatedEntryDpp(params: {
  amount: number;
  promoType: string;
  formPpnType?: PpnType | "" | null;
  effectivePpnRate: number;
  selectedPphRate?: number | null;
  matchedPromo?: MasterPromo | null;
}): { dpp: number; isInclusiveTax: boolean } {
  const {
    amount,
    promoType,
    formPpnType,
    effectivePpnRate,
    selectedPphRate,
    matchedPromo,
  } = params;
  const inclusivePromoType =
    matchedPromo?.ppn_type && isPpnInclusiveType(matchedPromo.ppn_type)
      ? matchedPromo.ppn_type
      : null;
  const guardPpnType =
    inclusivePromoType ??
    (promoType === "OFF_INVOICE" ? "" : (formPpnType || "PPN_KELUARAN"));
  const guardPpnRate = matchedPromo?.ppn_rate ?? effectivePpnRate;
  const guardPphRate =
    selectedPphRate != null ? selectedPphRate : (matchedPromo?.pph_rate ?? 0);
  const dpp = guardPpnType
    ? computeTaxBreakdown(amount, guardPpnType, guardPpnRate, guardPphRate).dpp
    : roundMoney2(amount);
  const isInclusiveTax = isPpnInclusiveType(guardPpnType);
  return { dpp, isInclusiveTax };
}

export function computeTax(
  grossAmount: number,
  useTax: boolean,
  taxRate: number,
) {
  const rate = useTax ? Math.min(Math.max(taxRate, 0), 100) : 0;
  const dpp = rate > 0 ? grossAmount / (1 + rate / 100) : grossAmount;

  return {
    rate,
    dpp,
    taxAmount: grossAmount - dpp,
  };
}

export function computePph(dpp: number, rate: number): number {
  if (!Number.isFinite(dpp) || dpp <= 0 || !Number.isFinite(rate) || rate <= 0) {
    return 0;
  }
  return Math.round(((dpp * rate) / 100) * 100) / 100;
}

export function getMissingFields(values: PromoFormValues) {
  const missing: string[] = [];

  if (!values.promoCode.trim()) missing.push("Kode Promo");
  if (!values.promoType) missing.push("Jenis Promo");
  if (!values.namaPromo.trim()) missing.push("Nama Promo");
  if (parseNumericInput(values.grossAmount) <= 0) missing.push("Nominal");

  return missing;
}

export function getDraftConfidence(draft: PromoDraft) {
  const fields: Array<[boolean, number | null]> = [
    [Boolean(draft.promoCode.trim()), draft.meta.promoCode?.confidence ?? 0],
    [Boolean(draft.namaPromo.trim()), draft.meta.namaPromo?.confidence ?? 0],
    [
      parseNumericInput(draft.grossAmount) > 0,
      draft.meta.grossAmount?.confidence ?? 0,
    ],
  ];

  return fields.reduce((lowest, [isPresent, confidence]) => {
    if (!isPresent) return 0;
    return Math.min(lowest, confidence ?? 0);
  }, 1);
}

export function isDraftReady(draft: PromoDraft) {
  return (
    !draft.submitted &&
    getMissingFields(draft).length === 0 &&
    getDraftConfidence(draft) >= LOW_CONFIDENCE_THRESHOLD
  );
}

export function getDraftStatus(draft: PromoDraft): DraftStatus {
  if (draft.submitted) return "submitted";
  return isDraftReady(draft) ? "ready" : "needs_review";
}

export function isValidPromoType(value: string): value is PromoFormValues["promoType"] {
  return PROMO_TYPES.some((type) => type.value === value);
}

export function getMimeLabel(mimeType: string) {
  if (mimeType === "application/pdf") return "PDF";
  if (mimeType === "image/jpeg") return "JPG";
  if (mimeType === "image/png") return "PNG";
  if (mimeType === "image/webp") return "WebP";
  return "Dokumen";
}

export async function detectFileMime(file: File) {
  const bytes = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  const startsWith = (signature: number[]) =>
    signature.every((byte, index) => bytes[index] === byte);

  if (startsWith([0x25, 0x50, 0x44, 0x46])) return "application/pdf";
  if (startsWith([0xff, 0xd8, 0xff])) return "image/jpeg";
  if (startsWith([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) {
    return "image/png";
  }

  const header = String.fromCharCode(...bytes.slice(0, 4));
  const format = String.fromCharCode(...bytes.slice(8, 12));
  if (header === "RIFF" && format === "WEBP") return "image/webp";

  return null;
}

function mapSource(source?: string): PromoSource {
  switch (source) {
    case "FILENAME":
      return "file_name";
    case "HUMAN":
      return "manual";
    case "MASTER":
      return "master";
    default:
      return "ai";
  }
}

function metaFrom(provenance: Provenance | undefined): FieldMeta {
  return {
    source: mapSource(provenance?.source),
    confidence:
      typeof provenance?.confidence === "number" ? provenance.confidence : null,
  };
}

const FIELD_TO_DRAFT_KEY: Record<PromoFormField, string> = {
  promoCode: "kode_promo",
  criteria: "kriteria",
  promoType: "jenis_promo",
  namaPromo: "nama_promo",
  periodeMonth: "periode_month",
  outletName: "outlet_name",
  noDokumen: "no_dokumen",
  grossAmount: "nominal",
};

export function draftMetaFromProvenance(
  provenance: Record<string, Provenance> | undefined,
): Record<PromoFormField, FieldMeta> {
  const meta = {} as Record<PromoFormField, FieldMeta>;

  (Object.keys(FIELD_TO_DRAFT_KEY) as PromoFormField[]).forEach((field) => {
    meta[field] = metaFrom(provenance?.[FIELD_TO_DRAFT_KEY[field]]);
  });

  return meta;
}

function stringValue(value: unknown) {
  if (value === null || value === undefined) return "";
  return String(value);
}

export function formValuesFromDraft(draft: IntakeDraftPayload): PromoFormValues {
  const periodeMonth =
    draft.periode_month ||
    (draft.periode_start ? String(draft.periode_start).slice(0, 7) : "");
  const promoType = isValidPromoType(stringValue(draft.jenis_promo))
    ? (draft.jenis_promo as PromoFormValues["promoType"])
    : "OFF_INVOICE";

  return {
    promoCode: stringValue(draft.kode_promo),
    criteria: stringValue(draft.kriteria),
    promoType,
    namaPromo: stringValue(draft.nama_promo),
    periodeMonth,
    outletName: stringValue(draft.outlet_name),
    noDokumen: stringValue(draft.no_dokumen),
    grossAmount: draft.nominal ? String(draft.nominal) : "",
    ppnType: promoType === "OFF_INVOICE" ? "" : (draft.ppn_type || "PPN_KELUARAN"),
    pphRateId: draft.pph_rate_id ? String(draft.pph_rate_id) : "",
    notes: "",
  };
}

export function draftFieldsPatch(draft: PromoDraft) {
  return {
    kode_promo: draft.promoCode.trim() || null,
    kriteria: draft.criteria.trim() || null,
    jenis_promo: draft.promoType || null,
    nama_promo: draft.namaPromo.trim() || null,
    periode_month: draft.periodeMonth || null,
    outlet_name: draft.outletName.trim() || null,
    no_dokumen: draft.noDokumen.trim() || null,
    nominal: parseNumericInput(draft.grossAmount),
    ppn_type: draft.promoType === "OFF_INVOICE" ? null : (draft.ppnType || "PPN_KELUARAN"),
    pph_rate_id: draft.pphRateId || null,
  };
}
