import { AxiosError } from "axios";

import { api } from "@/services/api";
import type {
  IntakeItemDetail,
  IntakeJob,
  MasterPromo,
} from "@/types/promo";

export function getApiErrorMessage(
  error: unknown,
  fallback = "Terjadi kesalahan. Coba lagi.",
): string {
  if (error instanceof AxiosError && error.response) {
    return error.response.data?.error?.message || fallback;
  }
  if (error instanceof AxiosError) {
    return "Server tidak dapat dihubungi. Periksa koneksi Anda.";
  }
  if (error instanceof Error) return error.message;
  return fallback;
}

export async function searchMasterPromos(
  divisionId: string,
  query: string,
): Promise<MasterPromo[]> {
  const response = await api.get("/promo/master", {
    params: { division_id: divisionId, q: query },
  });
  return response.data.data as MasterPromo[];
}

export interface UploadResponse {
  job_id: string;
  status: string;
  items: {
    item_id: string;
    document_id: string;
    status: string;
    error: string | null;
  }[];
  rejected_files: { filename: string; error: string }[];
}

export async function uploadPromoDocuments(
  files: File[],
  onProgress?: (percent: number) => void,
): Promise<UploadResponse> {
  const form = new FormData();
  files.forEach((file) => form.append("files[]", file));

  const response = await api.post("/promo/intake/uploads", form, {
    onUploadProgress: (event) => {
      if (!onProgress || !event.total) return;
      onProgress(Math.round((event.loaded / event.total) * 100));
    },
  });

  return response.data as UploadResponse;
}

export async function getIntakeJob(jobId: string): Promise<IntakeJob> {
  const response = await api.get(`/promo/intake/jobs/${jobId}`);
  return response.data as IntakeJob;
}

export async function runIntakeJob(jobId: string): Promise<IntakeJob> {
  const response = await api.post(`/promo/intake/jobs/${jobId}/run`);
  return response.data as IntakeJob;
}

export async function cancelIntakeJob(jobId: string): Promise<void> {
  await api.post(`/promo/intake/jobs/${jobId}/cancel`);
}

export async function submitAllIntake(jobId: string): Promise<{
  submitted: number;
  skipped: { item_id: string; reason: string }[];
}> {
  const response = await api.post(`/promo/intake/jobs/${jobId}/submit-all`, {
    only_ready: true,
  });
  return response.data;
}

export async function getIntakeItem(
  itemId: string,
): Promise<IntakeItemDetail> {
  const response = await api.get(`/promo/intake/items/${itemId}`);
  return response.data as IntakeItemDetail;
}

export async function patchIntakeItem(
  itemId: string,
  fields: Record<string, unknown>,
): Promise<IntakeItemDetail> {
  const response = await api.patch(`/promo/intake/items/${itemId}`, { fields });
  return response.data as IntakeItemDetail;
}

export async function fetchDocumentPreview(
  documentId: string,
): Promise<string> {
  const response = await api.get(`/promo/documents/${documentId}/preview`, {
    responseType: "blob",
  });
  return URL.createObjectURL(response.data as Blob);
}

export interface ManualEntryPayload {
  division_id: string;
  jenis_promo: string;
  kode_promo: string;
  nama_promo: string;
  periode_type: "MONTH" | "RANGE";
  periode_month?: string | null;
  nominal: number;
  outlet_name?: string | null;
  no_dokumen?: string | null;
  kriteria?: string | null;
  is_ppn_included?: boolean;
}

export async function createManualEntry(
  payload: ManualEntryPayload,
): Promise<{ entri_id: string; promo_id: string }> {
  const response = await api.post("/promo/entri/manual", payload);
  return response.data.data;
}

export interface PromoEntryFilters {
  divisionId?: string;
  status?: string;
  source?: string;
  q?: string;
  page?: number;
  size?: number;
}

export interface PromoEntryRow {
  id: string;
  kode_promo: string;
  nama_promo: string;
  jenis_promo: string;
  periode: string | null;
  divisi: string | null;
  outlet_name: string | null;
  no_dokumen: string | null;
  tgl_dokumen: string | null;
  nominal: number;
  status: string;
  source: string;
  created_at: string;
  created_by: string | null;
  reject_reason: string | null;
}

export interface PromoEntryList {
  data: PromoEntryRow[];
  meta: {
    page: number;
    size: number;
    total: number;
    counts: Record<string, number>;
  };
}

export async function listPromoEntries(
  filters: PromoEntryFilters,
): Promise<PromoEntryList> {
  const response = await api.get("/promo/entri", {
    params: {
      division_id: filters.divisionId,
      status: filters.status || undefined,
      source: filters.source || undefined,
      q: filters.q || undefined,
      page: filters.page ?? 1,
      size: filters.size ?? 25,
    },
  });
  return response.data as PromoEntryList;
}

export async function approvePromoEntry(entriId: string): Promise<void> {
  await api.post(`/promo/entri/${entriId}/approve`);
}

export async function rejectPromoEntry(
  entriId: string,
  reason: string,
): Promise<void> {
  await api.post(`/promo/entri/${entriId}/reject`, { reason });
}

/** The server names the file with its run timestamp; keep that name. */
function filenameFromDisposition(header: string | undefined, fallback: string): string {
  if (!header) return fallback;
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (utf8) return decodeURIComponent(utf8[1].trim());
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain ? plain[1].trim() : fallback;
}

export async function downloadPromoExport(divisionId: string): Promise<void> {
  const response = await api.get("/promo/export.xlsx", {
    params: { division_id: divisionId },
    responseType: "blob",
  });

  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filenameFromDisposition(
    response.headers["content-disposition"] as string | undefined,
    "Export_Promo.xlsx",
  );
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export interface PromoEntryAuditRow {
  ts: string;
  action: string;
  field: string | null;
  old_value: string | null;
  new_value: string | null;
  actor: string | null;
}

export interface PromoEntryDetail extends PromoEntryRow {
  kriteria: string | null;
  confidence_min: number | null;
  provenance: Record<string, unknown>;
  submitted_at: string | null;
  approved_at: string | null;
  approved_by: string | null;
  document: {
    id: string;
    original_name: string | null;
    mime_detected: string | null;
    size_bytes: number | null;
    page_count: number | null;
  } | null;
  audit_trail: PromoEntryAuditRow[];
}

export async function getPromoEntryDetail(entriId: string): Promise<PromoEntryDetail> {
  const response = await api.get(`/promo/entri/${entriId}`);
  return response.data.data as PromoEntryDetail;
}