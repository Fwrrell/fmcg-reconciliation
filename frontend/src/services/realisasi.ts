import { api } from "./api";
import type { Realisasi, RealisasiStatus } from "@/types/finance";

export interface ListRealisasiParams {
  division_id?: string;
  promo_id?: string;
  periode_month?: string;
  status?: RealisasiStatus;
  kategori?: string;
  sumber?: string;
  q?: string;
  page?: number;
  size?: number;
}

export interface ListRealisasiResponse {
  data: Realisasi[];
  meta: {
    page: number;
    size: number;
    total: number;
    total_pages: number;
  };
}

export interface GenerateRealisasiPayload {
  division_id?: string;
  periode_month: string;
  promo_ids?: string[];
  dry_run?: boolean;
}

export interface GenerateDryRunSummary {
  division_id?: string;
  periode_month: string;
  total_kwitansi_tersedia: number;
  total_nominal: number;
  total_program_tercakup: number;
  per_promo: {
    promo_id: string;
    kode_promo: string;
    nama_promo: string;
    jumlah_kwitansi: number;
    total_nominal: number;
  }[];
  programs?: {
    promo_id: string;
    kode_promo: string;
    nama_promo: string;
    jumlah_kwitansi: number;
    total_nominal: number;
  }[];
}

export interface CreateManualRealisasiPayload {
  division_id?: string;
  promo_id: string;
  periode_month: string;
  total_bruto: number;
  total_pembanding?: number;
  catatan?: string;
  items?: {
    outlet_name?: string;
    no_dokumen?: string;
    tgl_dokumen?: string;
    nilai_realisasi: number;
    nilai_pembanding?: number;
    keterangan?: string;
  }[];
}

export async function listRealisasi(params?: ListRealisasiParams): Promise<ListRealisasiResponse> {
  const resp = await api.get<ListRealisasiResponse>("/realisasi", { params });
  return resp.data;
}

export async function getRealisasiDetail(id: string): Promise<Realisasi> {
  const resp = await api.get<{ data: Realisasi }>(`/realisasi/${id}`);
  return resp.data.data;
}

export async function generateRealisasiPreview(
  payload: Omit<GenerateRealisasiPayload, "dry_run">
): Promise<GenerateDryRunSummary> {
  const resp = await api.post<{ data: any }>("/realisasi/generate", {
    ...payload,
    dry_run: true,
  });
  const raw = resp.data.data || {};
  const promoList = raw.per_promo || raw.programs || [];
  const totalNominal = raw.total_nominal !== undefined
    ? Number(raw.total_nominal)
    : promoList.reduce((acc: number, p: any) => acc + (Number(p.total_nominal) || 0), 0);
  const totalKwitansi = raw.total_kwitansi_tersedia !== undefined
    ? Number(raw.total_kwitansi_tersedia)
    : promoList.reduce((acc: number, p: any) => acc + (Number(p.jumlah_kwitansi) || 0), 0);
  const totalProgram = raw.total_program_tercakup !== undefined
    ? Number(raw.total_program_tercakup)
    : promoList.length;

  return {
    ...raw,
    total_nominal: totalNominal,
    total_kwitansi_tersedia: totalKwitansi,
    total_program_tercakup: totalProgram,
    per_promo: promoList,
    programs: promoList,
  };
}

export async function executeGenerateRealisasi(
  payload: Omit<GenerateRealisasiPayload, "dry_run">
): Promise<{ message: string; data: Realisasi[] }> {
  const resp = await api.post<{ message: string; data: Realisasi[] }>("/realisasi/generate", {
    ...payload,
    dry_run: false,
  });
  return resp.data;
}

export async function createManualRealisasi(
  payload: CreateManualRealisasiPayload
): Promise<Realisasi> {
  const resp = await api.post<{ data: Realisasi }>("/realisasi", payload);
  return resp.data.data;
}

export async function submitRealisasi(id: string): Promise<void> {
  await api.post(`/realisasi/${id}/submit`);
}

export async function approveRealisasi(id: string): Promise<void> {
  await api.post(`/realisasi/${id}/approve`);
}

export async function rejectRealisasi(id: string, catatan: string): Promise<void> {
  await api.post(`/realisasi/${id}/reject`, { reason: catatan, catatan });
}
