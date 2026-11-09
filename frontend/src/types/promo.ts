export const PROMO_TYPES = [
  { value: "OFF_INVOICE", label: "Off Invoice" },
  { value: "ON_INVOICE", label: "On Invoice" },
  { value: "CASH", label: "Cash" },
  { value: "RETUR", label: "Retur" },
  { value: "REMOVAL", label: "Removal" },
] as const;

export type PromoType = (typeof PROMO_TYPES)[number]["value"];

export type PromoSource = "file_name" | "ai" | "manual";

export interface FieldMeta {
  source: PromoSource;
  confidence: number | null;
}

export interface PromoFormValues {
  promoCode: string;
  criteria: string;
  promoType: PromoType | "";
  grossAmount: string;
  useTax: boolean;
  taxRate: string;
  notes: string;
}

export type PromoFormField =
  | "promoCode"
  | "criteria"
  | "promoType"
  | "grossAmount";

export type PromoFieldErrors = Partial<
  Record<PromoFormField | "taxRate", string>
>;

export interface PromoDraft extends PromoFormValues {
  id: string;
  fileName: string;
  fileSize: number;
  mimeType: string;
  sha256: string;
  previewUrl: string | null;
  method: "scan" | "bulk";
  handwrittenCode?: string;
  meta: Record<PromoFormField, FieldMeta>;
  submitted: boolean;
}

export interface MasterPromo {
  code: string;
  criteria: string;
  promoType: PromoType;
}

export interface ManualAttachment {
  id: string;
  name: string;
  size: number;
  mimeType: string;
  previewUrl: string | null;
}

export type NoticeTone = "success" | "warning" | "info";

export interface Notice {
  tone: NoticeTone;
  message: string;
}

export type DraftStatus = "ready" | "needs_review" | "submitted";
