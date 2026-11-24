import { api } from "./api";
import type {
  Claim,
  ClaimStatus,
  PrincipalStatus,
  AlokasiSuggestion,
  ClaimAlokasi,
} from "@/types/finance";

export interface ListClaimsParams {
  division_id?: string;
  promo_id?: string;
  periode_claim?: string;
  status?: ClaimStatus;
  status_principal?: PrincipalStatus;
  principal_status?: PrincipalStatus;
  q?: string;
  page?: number;
  size?: number;
}

export interface ListClaimsResponse {
  data: Claim[];
  meta: {
    page: number;
    size: number;
    total: number;
    total_pages: number;
  };
}

export interface CreateClaimPayload {
  division_id?: string;
  no_claim: string;
  tgl_claim: string;
  periode_claim: string;
  surat_tugas_no?: string;
  dpp: number;
  ppn?: number;
  pph?: number;
  ppn_amount?: number;
  pph_amount?: number;
  total_claim?: number;
  no_rekening_tujuan?: string;
  bank_tujuan?: string;
  nama_rekening_tujuan?: string;
  programs?: {
    promo_id: string;
    nominal_diajukan?: number;
    nominal?: number;
  }[];
  baris?: {
    outlet_name?: string;
    invoice_no?: string;
    nominal_baris: number;
    dpc_no?: string;
    nd_no?: string;
    keterangan?: string;
  }[];
  aliases?: {
    alias_type?: string;
    alias_value?: string;
    code?: string;
    source?: string;
    keterangan?: string;
  }[];
}

export interface UpdatePrincipalStatusPayload {
  status_principal: PrincipalStatus;
  principal_status?: PrincipalStatus;
  amount_approved_principal?: number;
  amount_approved?: number;
  tgl_pengajuan_principal?: string;
  tgl_persetujuan_principal?: string;
  catatan_principal?: string;
}

export interface AllocateClaimPayload {
  realisasi_baris_id: string;
  nominal: number;
  catatan?: string;
}

export function normalizeClaim(raw: any): Claim {
  if (!raw) return raw;
  const pStatus = (raw.principal_status || raw.status_principal || "BELUM_DIAJUKAN") as PrincipalStatus;
  const pApproved = raw.amount_approved !== undefined && raw.amount_approved !== null
    ? Number(raw.amount_approved)
    : (raw.amount_approved_principal !== undefined && raw.amount_approved_principal !== null ? Number(raw.amount_approved_principal) : null);
  const periode = raw.periode_claim || (raw.tgl_claim ? String(raw.tgl_claim).slice(0, 7) : "-");

  return {
    ...raw,
    status_principal: pStatus,
    amount_approved_principal: pApproved,
    periode_claim: periode,
    ppn: raw.ppn !== undefined ? Number(raw.ppn) : (raw.ppn_amount !== undefined ? Number(raw.ppn_amount) : 0),
    pph: raw.pph !== undefined ? Number(raw.pph) : (raw.pph_amount !== undefined ? Number(raw.pph_amount) : 0),
    programs: (raw.programs || []).map((cp: any) => ({
      ...cp,
      nominal_diajukan: cp.nominal_diajukan !== undefined ? Number(cp.nominal_diajukan) : Number(cp.nominal || 0),
    })),
  };
}

export async function listClaims(params?: ListClaimsParams): Promise<ListClaimsResponse> {
  const queryParams = {
    ...params,
    principal_status: params?.status_principal || params?.principal_status,
  };
  const resp = await api.get<ListClaimsResponse>("/claim", { params: queryParams });
  return {
    ...resp.data,
    data: (resp.data.data || []).map(normalizeClaim),
  };
}

export async function getClaimDetail(id: string): Promise<Claim> {
  const resp = await api.get<{ data: any }>(`/claim/${id}`);
  return normalizeClaim(resp.data.data);
}

export async function createClaim(payload: CreateClaimPayload): Promise<Claim> {
  const dpp = payload.dpp || 0;
  const ppn = payload.ppn ?? payload.ppn_amount ?? 0;
  const pph = payload.pph ?? payload.pph_amount ?? 0;
  const total = payload.total_claim ?? (dpp + ppn - pph);

  const mappedPayload = {
    ...payload,
    dpp,
    ppn,
    pph,
    ppn_amount: ppn,
    pph_amount: pph,
    total_claim: total,
    programs: (payload.programs || []).map((p) => {
      const nom = p.nominal !== undefined ? p.nominal : (p.nominal_diajukan !== undefined ? p.nominal_diajukan : total);
      return {
        ...p,
        nominal: nom,
        nominal_diajukan: nom,
      };
    }),
  };

  const resp = await api.post<{ data: any }>("/claim", mappedPayload);
  return normalizeClaim(resp.data.data);
}

export async function submitClaim(id: string): Promise<void> {
  await api.post(`/claim/${id}/submit`);
}

export async function approveClaim(id: string): Promise<void> {
  await api.post(`/claim/${id}/approve`);
}

export async function rejectClaim(id: string, catatan: string): Promise<void> {
  await api.post(`/claim/${id}/reject`, { reason: catatan, catatan });
}

export async function updatePrincipalStatus(
  id: string,
  payload: UpdatePrincipalStatusPayload
): Promise<Claim> {
  const mapped = {
    ...payload,
    principal_status: payload.status_principal || payload.principal_status,
    status_principal: payload.status_principal || payload.principal_status,
    amount_approved: payload.amount_approved ?? payload.amount_approved_principal,
    amount_approved_principal: payload.amount_approved_principal ?? payload.amount_approved,
    tgl_keputusan: payload.tgl_persetujuan_principal,
    tgl_persetujuan_principal: payload.tgl_persetujuan_principal,
    tgl_pengajuan: payload.tgl_pengajuan_principal,
    tgl_pengajuan_principal: payload.tgl_pengajuan_principal,
    principal_note: payload.catatan_principal,
    catatan_principal: payload.catatan_principal,
  };
  const resp = await api.post<{ data: any }>(`/claim/${id}/principal-status`, mapped);
  return normalizeClaim(resp.data.data);
}

export async function getAlokasiSuggestions(id: string): Promise<AlokasiSuggestion[]> {
  const resp = await api.get<{ data: AlokasiSuggestion[] }>(`/claim/${id}/alokasi/suggest`);
  return resp.data.data;
}

export async function allocateClaim(
  id: string,
  payload: AllocateClaimPayload
): Promise<ClaimAlokasi> {
  const resp = await api.post<{ data: ClaimAlokasi }>(`/claim/${id}/alokasi`, payload);
  return resp.data.data;
}

export async function removeAlokasi(claimId: string, alokasiId: string): Promise<void> {
  await api.delete(`/claim/${claimId}/alokasi/${alokasiId}`);
}
