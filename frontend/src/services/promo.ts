import { AxiosError } from "axios";

import { api } from "@/services/api";
import type {
  CheckMasterPromoCodeResult,
  IntakeItemDetail,
  IntakeJob,
  MasterPromo,
  MasterPromoDetail,
  PpnType,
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
  options?: {
    jenis?: string;
    status?: string;
    for_assign?: boolean;
    assign_context?: "entri" | "realisasi" | "claim";
    size?: number;
  },
): Promise<MasterPromo[]> {
  const response = await api.get("/promo/master", {
    params: {
      division_id: divisionId,
      q: query,
      jenis: options?.jenis || undefined,
      status: options?.status || undefined,
      for_assign: options?.for_assign ? "true" : undefined,
      assign_context: options?.assign_context || undefined,
      size: options?.size ?? 50,
    },
  });
  return response.data.data as MasterPromo[];
}

export async function getMasterPromoDetail(
  promoId: string,
): Promise<MasterPromoDetail> {
  const response = await api.get(`/promo/master/${promoId}`);
  return response.data.data as MasterPromoDetail;
}

export async function checkMasterPromoCode(
  divisionId: string,
  kodePromo: string,
): Promise<CheckMasterPromoCodeResult> {
  const response = await api.get("/promo/master/check-code", {
    params: {
      division_id: divisionId,
      kode_promo: kodePromo.trim(),
    },
  });
  return response.data.data as CheckMasterPromoCodeResult;
}

export interface ExistingCodeCheckSummary {
  blockedReasons: string[];
  existingPromos: MasterPromo[];
}

/** Check normalized promo codes against Master Promo before submitting entries. */
export async function checkPromoCodesBeforeSubmit(
  divisionId: string,
  codes: string[],
): Promise<ExistingCodeCheckSummary> {
  const seen = new Set<string>();
  const uniqueCodes: string[] = [];
  for (const raw of codes) {
    const trimmed = raw.trim();
    const key = trimmed.toUpperCase();
    if (trimmed && !seen.has(key)) {
      seen.add(key);
      uniqueCodes.push(trimmed);
    }
  }

  const blockedReasons: string[] = [];
  const existingPromos: MasterPromo[] = [];

  for (const code of uniqueCodes) {
    const res = await checkMasterPromoCode(divisionId, code);
    if (!res.exists || !res.promo) continue;
    if (!res.can_add_entri) {
      blockedReasons.push(
        res.block_reason || `Kode promo ${res.promo.kode_promo} sudah mencapai batas entri.`,
      );
    } else {
      existingPromos.push(res.promo);
    }
  }

  return { blockedReasons, existingPromos };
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

export async function saveIntakeDrafts(jobId: string): Promise<{
  created: number;
  updated: number;
  skipped: number;
}> {
  const response = await api.post(`/promo/intake/jobs/${jobId}/drafts`);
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
  ppn_type?: PpnType | null;
  pph_rate_id?: string | null;
  tgl_dokumen?: string | null;
  pph_rate?: number | null;
  pph_amount?: number | null;
  submit_now?: boolean;
  confirm_existing_promo?: boolean;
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
  forAssign?: boolean;
  q?: string;
  page?: number;
  size?: number;
}

export interface PromoEntryRow {
  id: string;
  promo_id?: string;
  kode_promo: string;
  nama_promo: string;
  jenis_promo: string;
  periode: string | null;
  divisi: string | null;
  outlet_name: string | null;
  no_dokumen: string | null;
  tgl_dokumen: string | null;
  nominal: number;
  realized_amount?: number;
  direct_claimed_amount?: number;
  claimed_amount?: number;
  outstanding_amount?: number;
  status: string;
  is_realized?: boolean;
  is_hidden?: boolean;
  hidden_reason?: string | null;
  visibility_status?: string;
  source: string;
  created_at: string;
  created_by: string | null;
  reject_reason: string | null;
  ppn_type?: PpnType | null;
  ppn_rate?: number;
  dpp_amount?: number | null;
  ppn_amount?: number | null;
  pph_rate_id?: string | null;
  pph_rate?: number | null;
  pph_amount?: number | null;
  pph_name?: string | null;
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
      for_assign: filters.forAssign ? "true" : undefined,
      q: filters.q || undefined,
      page: filters.page ?? 1,
      size: filters.size ?? 25,
    },
  });
  return response.data as PromoEntryList;
}

export async function approvePromoEntry(
  entriId: string,
  payload?: { ppn_type?: PpnType; pph_rate_id?: string | null },
): Promise<void> {
  await api.post(`/promo/entri/${entriId}/approve`, payload ?? {});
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

export interface PromoEntryRealisasiLink {
  id: string;
  baris_id: string;
  periode_month: string;
  no_nd: string | null;
  status: string;
  nominal: number;
}

export interface PromoEntryClaimLink {
  id: string;
  alokasi_id: string;
  no_claim: string;
  periode_claim: string;
  status: string;
  nominal: number;
  source: "DIRECT" | "REALISASI";
}

export interface PromoEntryDetail extends PromoEntryRow {
  is_ppn_included?: boolean;
  created_by_id?: string | null;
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
  realisasi_links?: PromoEntryRealisasiLink[];
  claim_links?: PromoEntryClaimLink[];
}

export async function getPromoEntryDetail(entriId: string): Promise<PromoEntryDetail> {
  const response = await api.get(`/promo/entri/${entriId}`);
  return response.data.data as PromoEntryDetail;
}

export async function submitPromoEntry(entriId: string): Promise<void> {
  await api.post(`/promo/entri/${entriId}/submit`);
}

export async function updatePromoEntry(
  entriId: string,
  payload: {
    nominal?: number;
    outlet_name?: string | null;
    no_dokumen?: string | null;
    tgl_dokumen?: string | null;
    periode_month?: string | null;
    is_ppn_included?: boolean;
    ppn_type?: PpnType | null;
    pph_rate_id?: string | null;
    kriteria?: string | null;
    pph_amount?: number | null;
    submit_now?: boolean;
  },
): Promise<{ id: string; status: string }> {
  const response = await api.patch(`/promo/entri/${entriId}`, payload);
  return response.data.data;
}

export interface MasterPromoPayload {
  division_id: string;
  kode_promo: string;
  nama_promo: string;
  jenis_promo: string;
  periode_type?: string;
  periode_month?: string | null;
  periode_start?: string | null;
  periode_end?: string | null;
  budget_gross?: number | null;
  budget_dpp?: number | null;
  budget_soft?: number | null;
  is_ppn_included?: boolean;
  ppn_type?: PpnType;
  pph_rate_id?: string | null;
  allow_multi_entri?: boolean;
  max_entri?: number | null;
  is_budget_locked?: boolean;
}

export async function createMasterPromo(
  payload: MasterPromoPayload,
): Promise<MasterPromo> {
  const response = await api.post("/promo/master", payload);
  return response.data.data as MasterPromo;
}

export async function updateMasterPromo(
  id: string,
  payload: Partial<MasterPromoPayload>,
): Promise<MasterPromo> {
  const response = await api.patch(`/promo/master/${id}`, payload);
  return response.data.data as MasterPromo;
}

export interface PromoAuditItem {
  id: number;
  ts: string;
  entity: string;
  entity_id: string;
  action: string;
  field: string | null;
  old_value: string | null;
  new_value: string | null;
  actor: string;
  division: string;
  detail: Record<string, unknown>;
}

export type PromoAuditRow = PromoAuditItem;

export async function getPromoAuditEvents(params?: {
  page?: number;
  size?: number;
  entity?: string;
  action?: string;
  division_id?: string;
}): Promise<{
  data: PromoAuditItem[];
  meta: { page: number; size: number; total: number; total_pages: number };
}> {
  const response = await api.get("/admin/audit-events/promo", { params });
  return response.data;
}

// ============================================================================
// Shared Import Engine Services
// ============================================================================

export interface ImportBatchItem {
  id: string;
  file_type: string;
  filename: string;
  status: string;
  total_rows: number;
  valid_rows?: number;
  warning_rows?: number;
  error_rows?: number;
  created_at: string;
  posted_at: string | null;
  summary: Record<string, unknown> | null;
  created_by?: string | null;
  created_by_name?: string | null;
  submitted_by?: string | null;
  submitted_by_name?: string | null;
  submitted_at?: string | null;
  approved_by?: string | null;
  approved_by_name?: string | null;
  approved_at?: string | null;
  reject_reason?: string | null;
}

export type ImportBatchRow = ImportBatchItem;

export interface ImportBatchDetail extends ImportBatchItem {
  division_id: string;
  file_hash: string;
  valid_rows: number;
  warning_rows: number;
  error_rows: number;
  existing_promo_warning?: {
    promo_id: string;
    kode_promo: string;
    nama_promo: string;
    entri_count: number;
    allow_multi_entri: boolean;
    max_entri: number | null;
  } | null;
}

export interface ImportRowItem {
  id: string;
  row_index: number;
  raw_data: Record<string, unknown>;
  parsed_data: Record<string, unknown>;
  validation_status: "VALID" | "WARNING" | "ERROR" | "IGNORED";
  validation_message: string | null;
  is_ignored: boolean;
  resolved_promo_id: string | null;
  resolved_claim_id?: string | null;
}

export type ImportItemRow = ImportRowItem;

export async function uploadImportFile(
  fileOrDivisionId: File | string,
  profileOrFile: string | File,
  divisionIdOrProfile?: string,
): Promise<{ batch_id: string; file_type: string; filename: string; total_rows: number }> {
  let file: File;
  let divisionId: string;
  let fileType: string | undefined;

  if (fileOrDivisionId instanceof File) {
    file = fileOrDivisionId;
    fileType = typeof profileOrFile === "string" ? profileOrFile : undefined;
    divisionId = divisionIdOrProfile || "";
  } else {
    divisionId = fileOrDivisionId;
    file = profileOrFile as File;
    fileType = divisionIdOrProfile;
  }

  const form = new FormData();
  form.append("file", file);
  form.append("division_id", divisionId);
  if (fileType) form.append("file_type", fileType);

  const response = await api.post("/imports", form);
  return response.data.data;
}

export async function listImportBatches(
  divisionId: string,
  filters?: { status?: string; file_type?: string; q?: string },
): Promise<ImportBatchItem[]> {
  const response = await api.get("/imports", {
    params: { division_id: divisionId, ...(filters ?? {}) },
  });
  return response.data.data as ImportBatchItem[];
}

export async function getImportBatch(
  batchId: string,
): Promise<ImportBatchDetail> {
  const response = await api.get(`/imports/${batchId}`);
  return response.data.data as ImportBatchDetail;
}

export async function listImportBatchRows(
  batchId: string,
  page = 1,
  size = 50,
): Promise<{
  data: ImportRowItem[];
  meta: { page: number; size: number; total: number; total_pages: number };
  counts?: { total: number; valid: number; warning: number; error: number };
}> {
  const response = await api.get(`/imports/${batchId}/rows`, {
    params: { page, size },
  });
  return response.data;
}

export async function updateImportRow(
  batchId: string,
  rowId: string,
  payload: {
    is_ignored?: boolean;
    ppn_type?: PpnType;
    pph_rate_id?: string | null;
    parsed_data?: Record<string, unknown>;
    resolved_promo_id?: string | null;
    resolved_claim_id?: string | null;
  },
): Promise<{
  id: string;
  is_ignored: boolean;
  validation_status: string;
  validation_message?: string | null;
  parsed_data?: Record<string, unknown>;
  resolved_promo_id?: string | null;
  resolved_claim_id?: string | null;
}> {
  const response = await api.patch(`/imports/${batchId}/rows/${rowId}`, payload);
  return response.data.data;
}

export async function bulkUpdateImportRowsTax(
  batchId: string,
  payload: {
    row_ids?: string[];
    ppn_type?: PpnType;
    pph_rate_id?: string | null;
    include_ignored?: boolean;
  },
): Promise<{
  updated_count: number;
  rows: Array<{
    id: string;
    parsed_data: Record<string, unknown>;
    validation_status: string;
    validation_message?: string | null;
  }>;
}> {
  const response = await api.patch(`/imports/${batchId}/rows/bulk-tax`, payload);
  return response.data.data;
}

export async function postImportBatch(
  batchId: string,
  options?: {
    allow_over_usage?: boolean;
    override_reason?: string;
    use_sum_alokasi?: boolean;
    confirm_over_claim?: boolean;
  },
): Promise<{
  batch_id: string;
  status: string;
  created_promos: number;
  updated_promos?: number;
  skipped_promos?: number;
  created_entries: number;
  created_usages?: number;
  usage_id?: string | null;
  created_cns?: number;
  created_alokasi?: number;
  skipped_cns?: number;
  created_jenis?: ("CN" | "TF")[];
}> {
  const response = await api.post(`/imports/${batchId}/post`, options ?? {});
  return response.data.data;
}

export async function cancelImportBatch(
  batchId: string,
): Promise<{ batch_id: string; status: string }> {
  const response = await api.post(`/imports/${batchId}/cancel`);
  return response.data.data;
}

export async function submitImportBatch(
  batchId: string,
): Promise<{ batch_id: string; status: string; eligible_rows: number }> {
  const response = await api.post(`/imports/${batchId}/submit`);
  return response.data.data;
}

export async function approveImportBatch(
  batchId: string,
): Promise<{
  batch_id: string;
  status: string;
  created_promos: number;
  updated_promos?: number;
  skipped_promos?: number;
  created_entries: number;
}> {
  const response = await api.post(`/imports/${batchId}/approve`);
  return response.data.data;
}

export async function rejectImportBatch(
  batchId: string,
  reason: string,
): Promise<{ batch_id: string; status: string; reject_reason: string }> {
  const response = await api.post(`/imports/${batchId}/reject`, { reason });
  return response.data.data;
}

export async function uploadExcelImport(
  file: File,
  divisionId: string,
  jenisPromo?: string,
  fileType: "FCID_MONITORING" | "KWITANSI_BP" | "PEMBAYARAN_DCV" = "FCID_MONITORING",
  jenisPembayaran?: string,
): Promise<{ batch_id: string; file_type: string; filename: string; total_rows: number }> {
  const form = new FormData();
  form.append("file", file);
  form.append("division_id", divisionId);
  form.append("file_type", fileType);
  if (jenisPromo) {
    form.append("jenis_promo", jenisPromo);
  }
  if (jenisPembayaran) {
    form.append("jenis_pembayaran", jenisPembayaran);
  }
  const response = await api.post("/imports", form);
  return response.data.data;
}
