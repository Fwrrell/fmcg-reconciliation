import { api } from "./api";
import type { RekapProgramRow } from "@/types/finance";

export interface GetRekapProgramParams {
  division_id?: string;
  periode_month?: string;
  periode_from?: string;
  periode_to?: string;
  kategori?: string;
  q?: string;
  page?: number;
  size?: number;
}

export interface GetRekapProgramResponse {
  data: RekapProgramRow[];
  summary: {
    total_anggaran: number;
    total_realisasi: number;
    total_claim: number;
    selisih_total: number;
    program_count: number;
  };
  meta: {
    page: number;
    size: number;
    total: number;
    total_pages: number;
  };
}

export async function getRekapProgram(
  params?: GetRekapProgramParams
): Promise<GetRekapProgramResponse> {
  const queryParams = {
    ...params,
    periode_from: params?.periode_from || params?.periode_month,
    periode_to: params?.periode_to || params?.periode_month,
  };

  const resp = await api.get<any>("/rekap/program", { params: queryParams });
  const raw = resp.data || {};
  const rawData: any[] = raw.data || [];

  const mappedData: RekapProgramRow[] = rawData.map((r: any) => {
    const anggaran = r.anggaran !== undefined && r.anggaran !== null ? Number(r.anggaran) : Number(r.budget_gross || 0);
    const totalRealisasi = r.total_realisasi !== undefined && r.total_realisasi !== null ? Number(r.total_realisasi) : Number(r.realisasi_total || 0);
    const totalClaim = r.total_claim !== undefined && r.total_claim !== null ? Number(r.total_claim) : Number(r.claim_total || 0);
    const selisih = r.selisih_realisasi_vs_claim !== undefined && r.selisih_realisasi_vs_claim !== null
      ? Number(r.selisih_realisasi_vs_claim)
      : totalRealisasi - totalClaim;
    const reconciled = r.status_reconciled !== undefined ? Boolean(r.status_reconciled) : Math.abs(selisih) < 0.01;
    const claimCount = r.claim_count !== undefined ? Number(r.claim_count) : (totalClaim > 0 ? 1 : 0);

    return {
      ...r,
      id: r.id || r.promo_id,
      promo_id: r.promo_id || r.id,
      kode_promo: r.kode_promo || "-",
      nama_promo: r.nama_promo || "-",
      kategori: r.kategori || r.jenis_promo || "UMUM",
      periode_month: r.periode_month || params?.periode_month || "-",
      anggaran,
      total_realisasi: totalRealisasi,
      total_claim: totalClaim,
      selisih_realisasi_vs_claim: selisih,
      selisih_anggaran_vs_claim: anggaran - totalClaim,
      status_reconciled: reconciled,
      claim_count: claimCount,
    };
  });

  const summary = raw.summary || {
    total_anggaran: mappedData.reduce((acc, r) => acc + (r.anggaran || 0), 0),
    total_realisasi: mappedData.reduce((acc, r) => acc + (r.total_realisasi || 0), 0),
    total_claim: mappedData.reduce((acc, r) => acc + (r.total_claim || 0), 0),
    selisih_total: mappedData.reduce((acc, r) => acc + (r.selisih_realisasi_vs_claim || 0), 0),
    program_count: raw.meta?.total ?? mappedData.length,
  };

  const meta = raw.meta || {
    page: params?.page || 1,
    size: params?.size || 25,
    total: mappedData.length,
    total_pages: 1,
  };

  return {
    data: mappedData,
    summary,
    meta,
  };
}

export async function downloadRekapExcel(params?: GetRekapProgramParams): Promise<void> {
  const queryParams = {
    ...params,
    periode_from: params?.periode_from || params?.periode_month,
    periode_to: params?.periode_to || params?.periode_month,
  };

  const response = await api.get("/rekap/program/export.xlsx", {
    params: queryParams,
    responseType: "blob",
  });

  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  const disp = response.headers["content-disposition"] as string | undefined;
  let filename = "Rekap_Program.xlsx";
  if (disp) {
    const m = /filename\*=UTF-8''([^;]+)/i.exec(disp);
    if (m) {
      filename = decodeURIComponent(m[1].trim());
    } else {
      const plain = /filename="?([^";]+)"?/i.exec(disp);
      if (plain) filename = plain[1].trim();
    }
  }
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function getRekapExcelUrl(params?: GetRekapProgramParams): string {
  const query = new URLSearchParams();
  if (params?.division_id) query.append("division_id", params.division_id);
  if (params?.periode_month) query.append("periode_month", params.periode_month);
  if (params?.kategori) query.append("kategori", params.kategori);
  const baseUrl = import.meta.env.VITE_API_URL || "";
  return `${baseUrl}/rekap/program/export.xlsx?${query.toString()}`;
}
