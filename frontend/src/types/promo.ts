export const PROMO_TYPES = [
  { value: "OFF_INVOICE", label: "Off Invoice" },
  { value: "ON_INVOICE", label: "On Invoice" },
  { value: "CASH", label: "Cash" },
  { value: "RETUR", label: "Retur" },
  { value: "REMOVAL", label: "Removal" },
] as const;

export const PROMO_TYPE_LABEL: Record<string, string> = {
  OFF_INVOICE: "Off Invoice",
  ON_INVOICE: "On Invoice",
  CASH: "Cash",
  RETUR: "Retur",
  REMOVAL: "Removal",
};

export type PpnType =
  | "PPN_KELUARAN"
  | "PPN_MASUKAN"
  | "PPN_DIRECT"
  | "TANPA_PPN"
  | "PPN_MASUKAN_SELL_OUT_FFI";

export const PPN_TYPE_OPTIONS: { value: PpnType; label: string }[] = [
  { value: "PPN_KELUARAN", label: "PPN Keluaran (Exclude PPN / DPP)" },
  { value: "PPN_MASUKAN", label: "PPN Masukan (Include PPN, PPh Terpisah)" },
  { value: "PPN_DIRECT", label: "PPN Direct (Include PPN, PPN Claim Rp 0)" },
  { value: "TANPA_PPN", label: "Tanpa PPN (Non-PKP / Bebas PPN)" },
];

export const PPN_TYPE_LABEL: Record<string, string> = {
  PPN_KELUARAN: "PPN Keluaran",
  PPN_MASUKAN: "PPN Masukan",
  PPN_DIRECT: "PPN Direct",
  TANPA_PPN: "Tanpa PPN",
  PPN_MASUKAN_SELL_OUT_FFI: "PPN Masukan Sell Out FFI",
};

export type PromoType = (typeof PROMO_TYPES)[number]["value"];

export type PromoSource = "file_name" | "ai" | "manual" | "master";

export interface FieldMeta {
  source: PromoSource;
  confidence: number | null;
}

export interface PromoFormValues {
  promoCode: string;
  criteria: string;
  promoType: PromoType | "";
  namaPromo: string;
  periodeMonth: string;
  outletName: string;
  noDokumen: string;
  grossAmount: string;
  ppnType: PpnType | "";
  pphRateId: string;
  notes: string;
}

export type PromoFormField =
  | "promoCode"
  | "criteria"
  | "promoType"
  | "namaPromo"
  | "periodeMonth"
  | "outletName"
  | "noDokumen"
  | "grossAmount";

export type PromoFieldErrors = Partial<
  Record<PromoFormField | "ppnType" | "pphRateId", string>
>;

export interface Provenance {
  value: unknown;
  source: string;
  confidence?: number | null;
}

export interface IntakeDraftPayload {
  kode_promo?: string | null;
  kriteria?: string | null;
  jenis_promo?: string | null;
  nama_promo?: string | null;
  periode_month?: string | null;
  periode_start?: string | null;
  periode_end?: string | null;
  outlet_name?: string | null;
  no_dokumen?: string | null;
  nominal?: number | null;
  is_ppn_included?: boolean | null;
  ppn_type?: PpnType | null;
  pph_rate_id?: string | null;
  pph_rate?: number | null;
  pph_amount?: number | null;
}

export interface IntakeJobItem {
  item_id: string;
  seq: number;
  status: string;
  document_id: string | null;
  draft: IntakeDraftPayload;
  provenance?: Record<string, Provenance>;
  last_error: string | null;
}

export interface IntakeJob {
  id: string;
  status: string;
  progress: {
    total: number;
    done: number;
    failed: number;
    pending: number;
    ready_for_submit_all: number;
    needs_review: number;
  };
  items: IntakeJobItem[];
  paused_until: string | null;
}

export interface IntakeItemDetail {
  id: string;
  status: string;
  draft: IntakeDraftPayload;
  provenance: Record<string, Provenance>;
  last_error: string | null;
  document: {
    id: string | null;
    original_name: string | null;
    preview_url: string | null;
  };
}

export interface MasterPromo {
  id: string;
  kode_promo: string;
  nama_promo: string;
  jenis_promo: PromoType;
  periode_type: string;
  periode_month?: string | null;
  periode_start?: string | null;
  periode_end?: string | null;
  is_ppn_included?: boolean;
  ppn_type?: PpnType;
  ppn_rate?: number;
  ppn_amount?: number | null;
  pph_rate_id?: string | null;
  pph_rate?: number;
  pph_amount?: number | null;
  pph_name?: string | null;
  budget_dpp: number | null;
  budget_gross?: number | null;
  budget_soft?: number | null;
  budget_used?: number | null;
  budget_remaining?: number | null;
  realisasi_used?: number | null;
  realisasi_remaining?: number | null;
  claim_used?: number | null;
  claim_remaining?: number | null;
  entri_count?: number;
  entri_active_total?: number;
  is_claimable?: boolean;
  allow_multi_entri?: boolean;
  max_entri?: number | null;
  is_budget_locked?: boolean;
  status?: string;
  is_hidden?: boolean;
  hidden_reason?: string | null;
  visibility_status?: string;
  created_at?: string | null;
}

export interface CheckMasterPromoCodeResult {
  exists: boolean;
  can_add_entri: boolean;
  block_reason?: string | null;
  promo: MasterPromo | null;
}

export interface MasterPromoRealisasiLink {
  id: string;
  no_dokumen: string;
  periode_month: string | null;
  kategori: string | null;
  sumber: string;
  tgl_input: string | null;
  nominal: number;
  total_bruto: number;
  status: string;
  is_hidden: boolean;
  visibility_status: string;
}

export interface MasterPromoClaimLink {
  id: string;
  no_claim: string;
  tgl_claim: string | null;
  nominal: number;
  total_claim: number;
  status: string;
  principal_status: string;
  is_hidden: boolean;
  visibility_status: string;
}

export interface MasterPromoEntriLink {
  id: string;
  no_dokumen: string | null;
  outlet_name: string | null;
  tgl_dokumen: string | null;
  nominal: number;
  status: string;
  source: string;
  is_realized: boolean;
  is_hidden: boolean;
  visibility_status: string;
}

export interface MasterPromoDetail extends MasterPromo {
  division_id: string;
  realisasi_allocations: MasterPromoRealisasiLink[];
  claim_allocations: MasterPromoClaimLink[];
  entri_list: MasterPromoEntriLink[];
}

export interface PromoDraft extends PromoFormValues {
  id: string;
  itemId: string;
  documentId: string | null;
  fileName: string;
  /** null when the backend does not report it; never guess a size. */
  fileSize: number | null;
  /** null when unknown; the intake job endpoint does not return the mime type. */
  mimeType: string | null;
  previewUrl: string | null;
  method: "scan" | "bulk";
  handwrittenCode?: string;
  meta: Record<PromoFormField, FieldMeta>;
  serverStatus: string;
  submitted: boolean;
  error?: string | null;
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
