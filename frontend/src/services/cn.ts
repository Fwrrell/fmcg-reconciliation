import { api } from "./api";
import type {
  CnDetail,
  CnJenis,
  CnListItem,
  CnSearchItem,
  CnStatus,
  CnSumber,
  CnUsage,
  CnUsageDetail,
  CnUsageLink,
  CnUsageLinkStatus,
  CreateCnPayload,
  CreateCnUsagePayload,
} from "@/types/cn";

export interface ListCreditNotesParams {
  division_id?: string;
  periode_from?: string;
  periode_to?: string;
  status?: CnStatus | "HIDDEN";
  sumber?: CnSumber;
  jenis?: CnJenis;
  claim_id?: string;
  q?: string;
  page?: number;
  size?: number;
}

export interface ListCreditNotesResponse {
  data: CnListItem[];
  meta: {
    page: number;
    size: number;
    total: number;
    total_pages: number;
  };
}

export async function listCreditNotes(
  params?: ListCreditNotesParams,
): Promise<ListCreditNotesResponse> {
  const resp = await api.get<ListCreditNotesResponse>("/cn", { params });
  return resp.data;
}

function filenameFromDisposition(header: string | undefined, fallback: string): string {
  if (!header) return fallback;
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (utf8) return decodeURIComponent(utf8[1].trim());
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain ? plain[1].trim() : fallback;
}

export async function downloadCnExport(
  params?: Omit<ListCreditNotesParams, "page" | "size">,
): Promise<void> {
  const response = await api.get("/cn/export.xlsx", {
    params,
    responseType: "blob",
  });

  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filenameFromDisposition(
    response.headers["content-disposition"] as string | undefined,
    "Export_CN.xlsx",
  );
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function getCreditNoteDetail(id: string): Promise<CnDetail> {
  const resp = await api.get<{ data: CnDetail }>(`/cn/${id}`);
  return resp.data.data;
}

export async function createCreditNote(payload: CreateCnPayload): Promise<CnDetail> {
  const resp = await api.post<{ data: CnDetail }>("/cn", payload);
  return resp.data.data;
}

export async function updateCreditNote(
  id: string,
  payload: Partial<CreateCnPayload>,
): Promise<CnDetail> {
  const resp = await api.patch<{ data: CnDetail }>(`/cn/${id}`, payload);
  return resp.data.data;
}

export async function submitCreditNote(
  id: string,
  payload?: { confirm_over_claim?: boolean },
): Promise<void> {
  await api.post(`/cn/${id}/submit`, payload ?? {});
}

export async function approveCreditNote(id: string): Promise<void> {
  await api.post(`/cn/${id}/approve`);
}

export async function rejectCreditNote(id: string, reason: string): Promise<void> {
  await api.post(`/cn/${id}/reject`, { reason });
}

export async function addCnAlokasi(
  cnId: string,
  payload: { claim_id: string; nominal: number; catatan?: string; confirm_over_claim?: boolean },
): Promise<CnDetail> {
  const resp = await api.post<{ data: CnDetail }>(`/cn/${cnId}/alokasi`, payload);
  return resp.data.data;
}

export async function updateCnAlokasi(
  cnId: string,
  alokasiId: string,
  payload: { nominal?: number; catatan?: string; confirm_over_claim?: boolean },
): Promise<CnDetail> {
  const resp = await api.patch<{ data: CnDetail }>(
    `/cn/${cnId}/alokasi/${alokasiId}`,
    payload,
  );
  return resp.data.data;
}

export async function removeCnAlokasi(
  cnId: string,
  alokasiId: string,
): Promise<CnDetail> {
  const resp = await api.delete<{ data: CnDetail }>(
    `/cn/${cnId}/alokasi/${alokasiId}`,
  );
  return resp.data.data;
}

export async function createCnKoreksi(
  cnId: string,
  payload?: { no_cn?: string; tgl_cn?: string; catatan?: string },
): Promise<CnDetail> {
  const resp = await api.post<{ data: CnDetail }>(
    `/cn/${cnId}/koreksi`,
    payload ?? {},
  );
  return resp.data.data;
}

export async function searchCreditNotes(
  q: string,
  limit = 20,
  options?: { for_assign?: boolean },
): Promise<CnSearchItem[]> {
  const resp = await api.get<{ data: CnSearchItem[] }>("/cn/search", {
    params: {
      q,
      limit,
      for_assign: options?.for_assign ? "true" : undefined,
    },
  });
  return resp.data.data;
}

export interface ListCnUsagesParams {
  division_id?: string;
  periode_from?: string;
  periode_to?: string;
  status?: CnStatus | "HIDDEN";
  sumber?: CnSumber;
  cn_id?: string;
  q?: string;
  page?: number;
  size?: number;
}

export interface ListCnUsagesResponse {
  data: CnUsage[];
  meta: {
    page: number;
    size: number;
    total: number;
    total_pages: number;
  };
}

export async function listCnUsages(
  params?: ListCnUsagesParams,
): Promise<ListCnUsagesResponse> {
  const resp = await api.get<ListCnUsagesResponse>("/cn-terpakai", { params });
  return resp.data;
}

export async function getCnUsageDetail(id: string): Promise<CnUsageDetail> {
  const resp = await api.get<{ data: CnUsageDetail }>(`/cn-terpakai/${id}`);
  return resp.data.data;
}

export async function createCnUsage(
  payload: CreateCnUsagePayload,
): Promise<CnUsageDetail> {
  const resp = await api.post<{ data: CnUsageDetail }>("/cn-terpakai", payload);
  return resp.data.data;
}

export async function updateCnUsage(
  id: string,
  payload: Partial<CreateCnUsagePayload>,
): Promise<CnUsageDetail> {
  const resp = await api.patch<{ data: CnUsageDetail }>(
    `/cn-terpakai/${id}`,
    payload,
  );
  return resp.data.data;
}

export async function submitCnUsage(id: string): Promise<void> {
  await api.post(`/cn-terpakai/${id}/submit`);
}

export async function approveCnUsage(id: string): Promise<void> {
  await api.post(`/cn-terpakai/${id}/approve`);
}

export async function rejectCnUsage(id: string, reason: string): Promise<void> {
  await api.post(`/cn-terpakai/${id}/reject`, { reason });
}

export async function createCnUsageKoreksi(
  usageId: string,
  payload?: { no_usage?: string; tgl_bayar?: string; catatan?: string },
): Promise<CnUsageDetail> {
  const resp = await api.post<{ data: CnUsageDetail }>(
    `/cn-terpakai/${usageId}/koreksi`,
    payload ?? {},
  );
  return resp.data.data;
}

export async function suggestCnUsageLinks(
  usageId: string,
): Promise<CnUsageLink[]> {
  const resp = await api.get<{ data: CnUsageLink[] }>(
    `/cn-terpakai/${usageId}/usulan`,
  );
  return resp.data.data;
}

export async function confirmCnUsageLink(
  usageId: string,
  linkId: string,
  payload: { status: CnUsageLinkStatus; nominal?: number },
): Promise<CnUsageLink> {
  const resp = await api.patch<{ data: CnUsageLink }>(
    `/cn-terpakai/${usageId}/link/${linkId}`,
    payload,
  );
  return resp.data.data;
}
