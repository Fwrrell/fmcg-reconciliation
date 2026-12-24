export type CnStatus = "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED";
export type CnJenis = "CN" | "TF";
export type CnSumber = "IMPORT" | "MANUAL" | "LEGACY";
export type CnStatusSelisih = "PEMBULATAN" | "LUAR_BIASA" | "LEBIH" | "KURANG";
export type CnPaymentStatus =
  | "BELUM_DIPAKAI"
  | "SEBAGIAN"
  | "TERPAKAI_PENUH"
  | "LEBIH_PAKAI";
export type CnSignConvention = "POTONGAN_NEGATIF" | "NILAI_POSITIF";
export type CnUsageLinkStatus = "SARAN" | "DIKONFIRMASI";
export type CnUsageJenisDokumen = "DO" | "KWITANSI" | "INVOICE" | "TIDAK_DIKETAHUI";

export interface CnClaimSummary {
  claim_id: string;
  no_claim: string | null;
  nominal: number;
  selisih: number | null;
}

export interface CnListItem {
  id: string;
  division_id: string;
  no_cn: string;
  tgl_cn: string | null;
  jenis: CnJenis;
  transfer_account?: string | null;
  total_cn: number;
  dpp: number | null;
  ppn_amount: number | null;
  pph_amount: number | null;
  total_net: number | null;
  status: CnStatus;
  is_hidden?: boolean;
  hidden_reason?: string | null;
  visibility_status?: string;
  sumber: CnSumber;
  is_locked: boolean;
  koreksi_dari_id: string | null;
  claim_summary: CnClaimSummary[];
  jumlah_claim: number;
  total_terpakai?: number;
  total_dipesan?: number;
  sisa?: number;
  status_pembayaran: CnPaymentStatus | string | null;
  created_by: string;
  created_at: string | null;
}

export interface CnAlokasiItem {
  id: string;
  credit_note_id: string;
  claim_id: string;
  no_claim: string | null;
  tgl_claim: string | null;
  claim_total: number | null;
  nominal: number;
  selisih: number | null;
  status_selisih: CnStatusSelisih | null;
  is_primary: boolean;
  catatan: string | null;
}

export interface CnAliasItem {
  id: string;
  source: string;
  code: string;
  created_at: string | null;
}

export interface CnAuditItem {
  id: number;
  ts: string | null;
  action: string;
  field: string | null;
  old_value: string | null;
  new_value: string | null;
  actor_id: string | null;
  actor: string | null;
  detail: Record<string, unknown> | null;
}

export interface CnDetail {
  id: string;
  division_id: string;
  no_cn: string;
  no_cn_norm: string;
  tgl_cn: string | null;
  jenis: CnJenis;
  transfer_account?: string | null;
  total_cn: number;
  is_ppn_included: boolean | null;
  ppn_rate: number | null;
  dpp: number | null;
  ppn_amount: number | null;
  pph_rate: number | null;
  pph_amount: number | null;
  total_net: number | null;
  status: CnStatus;
  is_hidden?: boolean;
  hidden_reason?: string | null;
  visibility_status?: string;
  sumber: CnSumber;
  status_source: string | null;
  is_locked: boolean;
  koreksi_dari_id: string | null;
  catatan: string | null;
  created_by: string;
  created_by_name: string | null;
  submitted_at: string | null;
  approved_by: string | null;
  approved_by_name: string | null;
  approved_at: string | null;
  reject_reason: string | null;
  created_at: string | null;
  updated_at: string | null;
  status_pembayaran: CnPaymentStatus | string | null;
  total_terpakai?: number;
  total_dipesan?: number;
  sisa?: number;
  belum_tersedia?: boolean;
  alokasi: CnAlokasiItem[];
  aliases: CnAliasItem[];
  pemakaian?: CnPemakaianItem[];
  audit: CnAuditItem[];
}

export interface CreateCnAlokasiPayload {
  claim_id: string;
  nominal?: number;
  is_primary?: boolean;
  catatan?: string;
}

export interface CreateCnPayload {
  no_cn: string;
  tgl_cn: string;
  jenis?: CnJenis;
  transfer_account?: string | null;
  total_cn?: number;
  dpp?: number;
  ppn_amount?: number;
  pph_amount?: number;
  is_ppn_included?: boolean;
  catatan?: string;
  confirm_over_claim?: boolean;
  alokasi: CreateCnAlokasiPayload[];
}

export interface CnSearchItem {
  id: string;
  no_cn: string;
  tgl_cn: string | null;
  jenis: CnJenis;
  transfer_account?: string | null;
  total_cn: number;
  total_terpakai?: number;
  total_dipesan?: number;
  sisa?: number;
  status_pembayaran?: CnPaymentStatus | string | null;
  status: CnStatus;
  is_hidden?: boolean;
  visibility_status?: string;
  sumber: CnSumber;
}

export interface CnPemakaianItem {
  usage_id: string;
  no_usage: string;
  tgl_bayar: string | null;
  total: number;
  nominal: number;
  status: CnStatus;
  sumber: CnSumber;
  koreksi_dari_id: string | null;
}

export interface CnUsage {
  id: string;
  division_id: string;
  no_usage: string;
  tgl_bayar: string | null;
  total: number;
  sign_convention: CnSignConvention;
  unit: string | null;
  sumber: CnSumber;
  status: CnStatus;
  is_locked: boolean;
  koreksi_dari_id: string | null;
  jumlah_do: number;
  jumlah_cn: number;
  sum_do: number;
  sum_cn: number;
  selisih: number;
  created_at: string | null;
}

export interface CnUsageLink {
  id: string;
  cn_usage_do_id?: string;
  no_do?: string;
  nilai_do?: number;
  credit_note_id: string;
  no_cn: string | null;
  tgl_cn?: string | null;
  total_cn?: number | null;
  nominal: number;
  status: CnUsageLinkStatus;
  match_score: number | null;
  confirmed_by?: string | null;
  confirmed_at?: string | null;
}

export interface CnUsageDo {
  id: string;
  no_do: string;
  no_do_norm: string;
  jenis_dokumen: CnUsageJenisDokumen | null;
  tgl_dokumen: string | null;
  nilai: number;
  unit: string | null;
  keterangan: string | null;
  links: CnUsageLink[];
}

export interface CnUsageCnItem {
  credit_note_id: string;
  no_cn: string | null;
  tgl_cn: string | null;
  total_cn: number;
  nominal: number;
  status_pembayaran: CnPaymentStatus | string | null;
  sisa: number;
}

export interface CnUsageDetail {
  id: string;
  division_id: string;
  no_usage: string;
  no_usage_norm: string;
  tgl_bayar: string | null;
  total: number;
  sign_convention: CnSignConvention;
  unit: string | null;
  sumber: CnSumber;
  import_batch_id: string | null;
  status: CnStatus;
  is_locked: boolean;
  koreksi_dari_id: string | null;
  catatan: string | null;
  created_by: string;
  created_by_name: string | null;
  submitted_at: string | null;
  approved_by: string | null;
  approved_by_name: string | null;
  approved_at: string | null;
  reject_reason: string | null;
  created_at: string | null;
  updated_at: string | null;
  sum_do: number;
  sum_cn: number;
  selisih: number;
  warnings?: string[];
  baris: CnUsageDo[];
  cn_dipakai: CnUsageCnItem[];
  audit: CnAuditItem[];
}

export interface CreateCnUsageItemPayload {
  no_do: string;
  nilai: number;
  jenis_dokumen?: CnUsageJenisDokumen;
  tgl_dokumen?: string;
  keterangan?: string;
}

export interface CreateCnUsagePayload {
  no_usage?: string;
  tgl_bayar: string;
  unit?: string;
  sign_convention?: CnSignConvention;
  catatan?: string;
  items: CreateCnUsageItemPayload[];
  cn_ids: string[];
  cn_amounts?: Record<string, number>;
}
