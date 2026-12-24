import { api } from "./api";
import type { Realisasi, RealisasiStatus } from "@/types/finance";

export interface ListRealisasiParams {
  division_id?: string;
  promo_id?: string;
  periode_month?: string;
  status?: RealisasiStatus | "HIDDEN";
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

export interface GenerateKwitansiEntry {
  entri_id: string;
  promo_id: string;
  kode_promo: string | null;
  nama_promo: string | null;
  outlet_name: string | null;
  no_dokumen: string | null;
  tgl_dokumen: string | null;
  nominal_kwitansi: number;
  already_realized: number;
  direct_claimed: number;
  remaining_nominal: number;
  pph_amount: number;
}

export interface GenerateRealisasiPayload {
  division_id?: string;
  periode_month: string;
  promo_ids?: string[];
  selected_entries?: { entri_id: string; nominal: number }[];
  dry_run?: boolean;
}

export interface BudgetError {
  promo_id: string;
  kode_promo: string;
  budget: number;
  used: number;
  remaining: number;
  requested: number;
  message: string;
}

export interface GenerateDryRunSummary {
  division_id?: string;
  periode_month: string;
  total_kwitansi_tersedia: number;
  total_nominal: number;
  total_program_tercakup: number;
  kwitansi_sudah_terpakai?: number;
  budget_errors?: BudgetError[];
  budget_ok?: boolean;
  entries?: GenerateKwitansiEntry[];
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

export interface RealisasiProgramInput {
  promo_id: string;
  nominal: number;
}

export interface CreateManualRealisasiPayload {
  division_id?: string;
  promo_id?: string;
  periode_month: string;
  tgl_input?: string;
  kategori?: string;
  catatan?: string | null;
  no_nd?: string | null;
  total_bruto?: number;
  total_pembanding?: number | null;
  porsi_principal?: number;
  porsi_distributor?: number;
  is_ppn_included?: boolean;
  ppn_rate?: number;
  pph_amount?: number;
  programs?: RealisasiProgramInput[];
  items?: {
    promo_entri_id?: string | null;
    outlet_name?: string;
    no_dokumen?: string;
    no_nd?: string;
    tgl_dokumen?: string;
    nilai_realisasi: number;
    nilai_pembanding?: number | null;
    nilai_adjustment?: number | null;
    keterangan?: string;
  }[];
}

export interface UpdateRealisasiPayload {
  periode_month?: string;
  tgl_input?: string;
  kategori?: string;
  catatan?: string | null;
  no_nd?: string | null;
  total_bruto?: number;
  total_pembanding?: number | null;
  porsi_principal?: number;
  porsi_distributor?: number;
  is_ppn_included?: boolean;
  ppn_rate?: number;
  pph_amount?: number;
  programs?: RealisasiProgramInput[];
}

export interface UpdateRealisasiNdBarisInput {
  id: string;
  no_nd?: string | null;
  nilai_pembanding?: number | null;
  nilai_adjustment?: number | null;
}

export interface UpdateRealisasiNdItemInput {
  no_nd: string;
  nilai_pembanding?: number | null;
  catatan?: string | null;
}

export interface UpdateRealisasiNdPayload {
  no_nd?: string | null;
  total_pembanding?: number | null;
  nd_items?: UpdateRealisasiNdItemInput[];
  clear_baris_pembanding?: boolean;
  baris?: UpdateRealisasiNdBarisInput[];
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
    budget_errors: raw.budget_errors || [],
    budget_ok: raw.budget_ok ?? !(raw.budget_errors && raw.budget_errors.length > 0),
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

export async function updateRealisasi(
  id: string,
  payload: UpdateRealisasiPayload
): Promise<Realisasi> {
  const resp = await api.patch<{ message: string; data: Realisasi }>(`/realisasi/${id}`, payload);
  return resp.data.data;
}

export async function updateRealisasiNd(
  id: string,
  payload: UpdateRealisasiNdPayload
): Promise<Realisasi> {
  const resp = await api.patch<{ message: string; data: Realisasi }>(`/realisasi/${id}/nd`, payload);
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

export async function voidRealisasi(id: string, reason: string): Promise<Realisasi> {
  const resp = await api.post<{ message: string; data: Realisasi }>(`/realisasi/${id}/void`, { reason });
  return resp.data.data;
}

function filenameFromDisposition(header: string | undefined, fallback: string): string {
  if (!header) return fallback;
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (utf8) return decodeURIComponent(utf8[1].trim());
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain ? plain[1].trim() : fallback;
}

export async function downloadRealisasiExport(
  divisionId: string,
  filters?: {
    periode_month?: string;
    status?: string;
    q?: string;
  }
): Promise<void> {
  const response = await api.get("/realisasi/export.xlsx", {
    params: {
      division_id: divisionId,
      periode_month: filters?.periode_month || undefined,
      status: filters?.status === "ALL" ? undefined : filters?.status || undefined,
      q: filters?.q || undefined,
    },
    responseType: "blob",
  });

  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filenameFromDisposition(
    response.headers["content-disposition"] as string | undefined,
    "Export_Realisasi.xlsx"
  );
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
