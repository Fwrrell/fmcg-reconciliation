import { AxiosError } from "axios";

interface ErrorEnvelope {
  error?: { code?: string; message?: string } | string;
  message?: string;
}

/** The API sends `{ error: { code, message } }` or `{ error: "text" }`; both must read the same. */
export function getApiErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof AxiosError) {
    const data = error.response?.data as ErrorEnvelope | undefined;
    if (typeof data?.error === "string" && data.error.trim()) return data.error;
    if (data?.error && typeof data.error === "object" && data.error.message) return data.error.message;
    if (typeof data?.message === "string" && data.message.trim()) return data.message;
    if (error.code === "ERR_NETWORK") return "Server tidak dapat dihubungi. Periksa koneksi Anda.";
    if (error.response?.status === 503) return "Server sedang tidak tersedia. Coba lagi beberapa saat.";
  }
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

export function getApiErrorCode(error: unknown): string | null {
  if (!(error instanceof AxiosError)) return null;
  const data = error.response?.data as ErrorEnvelope | undefined;
  return typeof data?.error === "object" && data?.error?.code ? data.error.code : null;
}
