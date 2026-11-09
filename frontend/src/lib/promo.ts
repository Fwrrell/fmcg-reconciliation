import { PROMO_TYPES } from "@/types/promo";
import type {
  DraftStatus,
  MasterPromo,
  PromoDraft,
  PromoFormField,
  PromoFormValues,
  PromoType,
} from "@/types/promo";

export const MAX_FILE_SIZE = 20 * 1024 * 1024;
export const MAX_BULK_FILES = 200;
export const MAX_PDF_PAGES = 10;
export const LOW_CONFIDENCE_THRESHOLD = 0.75;
export const ACCEPTED_FILE_TYPES = ".pdf,.jpg,.jpeg,.png,.webp";

export const PROMO_TYPE_OPTIONS = PROMO_TYPES.map((type) => ({
  value: type.value,
  label: type.label,
}));

export const MASTER_PROMO_SEED: MasterPromo[] = [
  {
    code: "MTXX001",
    criteria: "RAFAKSI",
    promoType: "OFF_INVOICE",
  },
  {
    code: "238754",
    criteria: "QUANTITY",
    promoType: "ON_INVOICE",
  },
  {
    code: "PRM-2026-003",
    criteria: "Bundling Lebaran",
    promoType: "ON_INVOICE",
  }
];

export function parsePromoFileName(fileName: string) {
  const baseName = fileName.replace(/\.[a-z0-9]+$/i, "").trim();
  const [code = "", ...criteriaParts] = baseName.split(/\s+/);

  return {
    code,
    criteria: criteriaParts.join(" "),
  };
}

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
    maximumFractionDigits: 0,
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

export function computeTax(grossAmount: number, useTax: boolean, taxRate: number) {
  const rate = useTax ? Math.min(Math.max(taxRate, 0), 100) : 0;
  const dpp = rate > 0 ? grossAmount / (1 + rate / 100) : grossAmount;

  return {
    rate,
    dpp,
    taxAmount: grossAmount - dpp,
  };
}

export function getMissingFields(values: PromoFormValues) {
  const missing: string[] = [];

  if (!values.promoCode.trim()) missing.push("Kode Promo");
  if (!values.criteria.trim()) missing.push("Kriteria");
  if (!values.promoType) missing.push("Jenis Promo");
  if (parseNumericInput(values.grossAmount) <= 0) missing.push("Nominal");

  if (values.useTax) {
    const taxRate = parseTaxRate(values.taxRate);
    if (taxRate <= 0 || taxRate > 100) missing.push("Tarif PPN");
  }

  return missing;
}

export function getDraftConfidence(draft: PromoDraft) {
  const fields: Array<[boolean, number | null]> = [
    [Boolean(draft.promoCode.trim()), draft.meta.promoCode.confidence],
    [Boolean(draft.criteria.trim()), draft.meta.criteria.confidence],
    [Boolean(draft.promoType), draft.meta.promoType.confidence],
    [
      parseNumericInput(draft.grossAmount) > 0,
      draft.meta.grossAmount.confidence,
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

export function applyDraftPatch(
  draft: PromoDraft,
  patch: Partial<PromoFormValues>,
  manualFields: PromoFormField[] = [],
) {
  const meta = { ...draft.meta };

  manualFields.forEach((field) => {
    meta[field] = { source: "manual", confidence: 1 };
  });

  return { ...draft, ...patch, meta };
}

export function isValidPromoType(value: string): value is PromoType {
  return PROMO_TYPES.some((type) => type.value === value);
}

export function isExistingPromoCode(code: string) {
  const normalized = code.trim().toLowerCase();
  return MASTER_PROMO_SEED.some(
    (promo) => promo.code.toLowerCase() === normalized,
  );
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

export async function sha256File(file: File) {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());

  return Array.from(new Uint8Array(digest))
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");
}
