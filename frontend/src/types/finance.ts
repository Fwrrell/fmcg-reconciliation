export type RealisasiStatus = "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED" | "CANCELLED";
export type ClaimStatus = "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED";
export type PrincipalStatus =
  | "BELUM_DIAJUKAN"
  | "DIAJUKAN"
  | "DIVERIFIKASI"
  | "DISETUJUI"
  | "DITOLAK";

export interface RealisasiProgram {
  id: string;
  promo_id: string;
  kode_promo: string | null;
  nama_promo: string | null;
  nominal: number;
  is_primary: boolean;
}

export interface RealisasiBaris {
  id: string;
  realisasi_id?: string;
  promo_id?: string;
  promo_entri_id?: string | null;
  no_invoice: string | null;
  no_nd?: string | null;
  tgl_invoice: string | null;
  outlet_code?: string | null;
  outlet_name: string | null;
  salesman?: string | null;
  kode_principal?: string | null;
  jenis_dokumen?: string | null;
  kategori?: string | null;
  nilai_bruto?: number;
  porsi_principal?: number;
  porsi_distributor?: number;
  nilai_realisasi: number;
  nilai_pembanding: number | null;
  nilai_adjustment?: number | null;
  selisih_pembanding?: number | null;
  basis_realisasi: string;
  catatan?: string | null;
  created_at?: string;
}

export interface RealisasiNdItem {
  id?: string;
  no_nd: string;
  nilai_pembanding: number | null;
  nomor_faktur?: string | null;
  tanggal_pelunasan_nd?: string | null;
  rupiah_pelunasan_nd?: number | null;
  catatan?: string | null;
}

export interface Realisasi {
  id: string;
  division_id: string;
  promo_id: string;
  kode_promo: string | null;
  nama_promo: string | null;
  periode_month: string;
  tgl_input: string | null;
  kategori: string | null;
  sumber: string;
  total_bruto: number;
  total_claimed?: number;
  claim_remaining?: number;
  porsi_principal?: number;
  porsi_distributor?: number;
  is_ppn_included?: boolean;
  ppn_rate?: number;
  dpp?: number | null;
  ppn_amount?: number | null;
  pph_rate?: number | null;
  pph_amount?: number | null;
  total_net?: number | null;
  has_baris?: boolean;
  is_claimable?: boolean;
  is_locked?: boolean;
  status: RealisasiStatus;
  is_hidden?: boolean;
  hidden_reason?: string | null;
  visibility_status?: string;
  claim_links?: { id: string; no_claim: string; status: string; nominal: number }[];
  catatan: string | null;
  reject_reason?: string | null;
  void_reason?: string | null;
  voided_by?: string | null;
  voided_by_name?: string | null;
  voided_at?: string | null;
  created_by: string;
  created_by_name: string | null;
  approved_by: string | null;
  approved_by_name: string | null;
  created_at: string;
  approved_at: string | null;
  updated_at?: string;
  programs: RealisasiProgram[];
  no_nd?: string | null;
  header_no_nd?: string | null;
  header_total_pembanding?: number | null;
  nd_list?: string[];
  nd_items?: RealisasiNdItem[];
  has_pembanding?: boolean;
  total_pembanding: number | null;
  total_rupiah_pelunasan_nd?: number;
  selisih: number;
  baris_count?: number;
  baris?: RealisasiBaris[];
}

export interface ClaimProgram {
  id: string;
  promo_id: string;
  kode_promo: string | null;
  nama_promo: string | null;
  nominal: number;
  ppn_type?: string | null;
  ppn_rate?: number | null;
  dpp?: number | null;
  ppn_amount?: number | null;
  pph_rate_id?: string | null;
  pph_rate?: number | null;
  pph_amount?: number | null;
  is_primary?: boolean;
}

export interface ClaimBaris {
  id: string;
  claim_id?: string;
  no_invoice: string | null;
  tgl_invoice?: string | null;
  outlet_code?: string | null;
  outlet_name: string | null;
  dpp_distributor: number | null;
  ppn_distributor: number | null;
  pph_distributor?: number | null;
  amount_diajukan: number | null;
  amount_approved?: number | null;
}

export interface ClaimNoAlias {
  id: string;
  alias_type?: string;
  alias_value?: string;
  code?: string;
  source?: string;
  keterangan: string | null;
}

export interface ClaimAlokasi {
  id: string;
  claim_id?: string;
  target_type?: "REALISASI_BARIS" | "PROMO_ENTRI";
  realisasi_baris_id?: string | null;
  promo_entri_id?: string | null;
  no_invoice?: string | null;
  no_dokumen?: string | null;
  kode_promo?: string | null;
  outlet_name: string | null;
  nominal: number;
  catatan?: string | null;
  created_at?: string;
}

export interface Claim {
  id: string;
  division_id: string;
  no_claim: string;
  tgl_claim: string;
  periode_claim: string;
  dpp: number;
  ppn: number;
  pph: number;
  ppn_type?: string | null;
  ppn_rate?: number | null;
  pph_rate?: number | null;
  total_claim: number;
  cn_ceiling?: number;
  cn_allocated?: number;
  cn_remaining?: number;
  status: ClaimStatus;
  is_hidden?: boolean;
  hidden_reason?: string | null;
  visibility_status?: string;
  cn_links?: { id: string; no_cn: string; status: string; nominal: number }[];
  status_principal: PrincipalStatus;
  tgl_pengajuan_principal?: string | null;
  tgl_persetujuan_principal?: string | null;
  catatan_principal?: string | null;
  amount_approved_principal: number | null;
  created_by: string;
  created_by_name?: string | null;
  approved_by?: string | null;
  approved_by_name?: string | null;
  created_at: string;
  updated_at?: string;
  programs?: ClaimProgram[];
  baris?: ClaimBaris[];
  aliases?: ClaimNoAlias[];
  alokasi?: ClaimAlokasi[];
  total_alokasi?: number;
  sisa_alokasi?: number;
}

export interface AlokasiSuggestion {
  target_type?: "REALISASI_BARIS" | "PROMO_ENTRI";
  realisasi_baris_id: string | null;
  realisasi_id: string | null;
  promo_entri_id?: string | null;
  kode_promo: string | null;
  outlet_name: string | null;
  no_dokumen: string | null;
  tgl_dokumen: string | null;
  nilai_realisasi: number;
  already_allocated: number;
  remaining_unallocated: number;
  confidence_score: number;
  match_reasons: string[];
}

export interface RekapProgramRow {
  id: string;
  promo_id: string;
  kode_promo: string;
  nama_promo: string;
  kategori: string | null;
  periode_month: string | null;
  anggaran: number;
  total_realisasi: number;
  total_claim: number;
  selisih_realisasi_vs_claim: number;
  selisih_anggaran_vs_claim: number;
  status_reconciled: boolean;
  claim_count: number;
  cn_total?: number;
  cn_terpakai?: number;
  status_aging?: AgingStatus;
}

export type AgingStatus =
  | "SELESAI"
  | "SUDAH_CN_BELUM_DIPAKAI"
  | "SUDAH_CLAIM_BELUM_CN"
  | "BELUM_CLAIM";

export interface AgingRow {
  promo_id: string;
  kode_promo: string;
  nama_promo: string;
  periode: string;
  nilai_tertahan: number;
  status_aging: AgingStatus;
  realisasi_total: number;
  claim_total: number;
  cn_total: number;
  cn_terpakai: number;
}

export interface AgingAnomaly {
  kode: string;
  label: string;
  jumlah: number;
  nilai: number;
}

export interface AgingStatusTotal {
  jumlah: number;
  nilai: number;
}

export interface AgingStatusCardSummary extends AgingStatusTotal {
  status: AgingStatus;
  label: string;
}

export interface AgingSummary {
  BELUM_CLAIM: AgingStatusTotal;
  SUDAH_CLAIM_BELUM_CN: AgingStatusTotal;
  SUDAH_CN_BELUM_DIPAKAI: AgingStatusTotal;
  SELESAI: AgingStatusTotal;
  statuses: AgingStatusCardSummary[];
  status_order: AgingStatus[];
  total_nilai_tertahan: number;
  anomali_count: number;
  anomali: AgingAnomaly[];
}

export type AgingDetailKind = "realisasi" | "claim" | "credit_note" | "cn_usage";

export interface AgingDetailRow {
  id: string;
  kind: AgingDetailKind;
  source: AgingDetailKind;
  identifier: string;
  date: string | null;
  periode: string;
  promo_id: string;
  kode_promo: string;
  nama_promo: string;
  amount: number;
  status_dokumen: string;
  ref: {
    id: string;
    kind: AgingDetailKind;
  };
}

export interface SelisihDefinisiRow {
  promo_id: string;
  kode_promo: string;
  nama_promo: string;
  periode: string;
  kwitansi_total: number;
  dpp: number;
  ppn: number;
  pph: number;
  hasil_sistem: number;
  hasil_ledger_lama: number;
  selisih: number;
  penjelasan: string;
}
