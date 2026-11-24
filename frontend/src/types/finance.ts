export type RealisasiStatus = "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED";
export type ClaimStatus = "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED";
export type PrincipalStatus =
  | "BELUM_DIAJUKAN"
  | "DIAJUKAN"
  | "DIVERIFIKASI"
  | "DISETUJUI"
  | "DITOLAK";

export interface RealisasiBaris {
  id: string;
  realisasi_id: string;
  promo_entri_id: string;
  no_dokumen: string | null;
  tgl_dokumen: string | null;
  outlet_name: string | null;
  kategori: string | null;
  nilai_realisasi: number;
  nilai_pembanding: number | null;
  selisih: number;
  keterangan: string | null;
  created_at: string;
}

export interface Realisasi {
  id: string;
  division_id: string;
  promo_id: string;
  kode_promo: string | null;
  nama_promo: string | null;
  kategori: string | null;
  periode_month: string;
  sumber: "ROLLUP_KWITANSI" | "MANUAL" | "IMPORT_EXCEL";
  total_bruto: number;
  total_pembanding: number;
  selisih: number;
  status: RealisasiStatus;
  catatan: string | null;
  created_by: string;
  created_by_name: string | null;
  approved_by: string | null;
  approved_by_name: string | null;
  approved_at: string | null;
  created_at: string;
  updated_at: string;
  baris_count?: number;
  baris?: RealisasiBaris[];
}

export interface ClaimProgram {
  id: string;
  promo_id: string;
  kode_promo: string | null;
  nama_promo: string | null;
  kategori: string | null;
  nominal_diajukan: number;
}

export interface ClaimBaris {
  id: string;
  claim_id: string;
  outlet_id: string | null;
  outlet_name: string | null;
  invoice_no: string | null;
  dpc_no: string | null;
  nd_no: string | null;
  nominal_baris: number;
  keterangan: string | null;
}

export interface ClaimNoAlias {
  id: string;
  alias_type: string;
  alias_value: string;
  keterangan: string | null;
}

export interface ClaimAlokasi {
  id: string;
  claim_id: string;
  realisasi_baris_id: string;
  outlet_name: string | null;
  no_dokumen: string | null;
  nominal_realisasi: number;
  nominal_alokasi: number;
  catatan: string | null;
  created_at: string;
}

export interface Claim {
  id: string;
  division_id: string;
  no_claim: string;
  tgl_claim: string;
  periode_claim: string;
  surat_tugas_no: string | null;
  dpp: number;
  ppn: number;
  pph: number;
  total_claim: number;
  status: ClaimStatus;
  status_principal: PrincipalStatus;
  no_rekening_tujuan: string | null;
  bank_tujuan: string | null;
  nama_rekening_tujuan: string | null;
  tgl_pengajuan_principal: string | null;
  tgl_persetujuan_principal: string | null;
  catatan_principal: string | null;
  amount_approved_principal: number | null;
  created_by: string;
  created_by_name: string | null;
  approved_by: string | null;
  approved_by_name: string | null;
  created_at: string;
  updated_at: string;
  programs?: ClaimProgram[];
  baris?: ClaimBaris[];
  aliases?: ClaimNoAlias[];
  alokasi?: ClaimAlokasi[];
  total_alokasi?: number;
  sisa_alokasi?: number;
}

export interface AlokasiSuggestion {
  realisasi_baris_id: string;
  realisasi_id: string;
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
}
