import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";
import { useAuthStore } from "@/store/useAuthStore";

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL,
  withCredentials: true,
});

const AUTH_PATHS = ["/auth/login", "/auth/refresh", "/auth/logout"];

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

let refreshPromise: Promise<string> | null = null;
let bootstrapPromise: Promise<void> | null = null;

async function refreshAccessToken(): Promise<string> {
  if (!refreshPromise) {
    refreshPromise = api
      .post("/auth/refresh")
      .then((response) => {
        const token = response.data.access_token as string;
        useAuthStore.getState().setToken(token);
        return token;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }

  return refreshPromise;
}

export function bootstrapAuth(): Promise<void> {
  if (!bootstrapPromise) {
    bootstrapPromise = (async () => {
      try {
        const token = await refreshAccessToken();
        const response = await api.get("/auth/me");
        const data = response.data;

        useAuthStore.getState().setAuth(
          token,
          data.user,
          data.divisions,
          data.active_division_id,
        );
      } catch {
        useAuthStore.getState().clearAuth();
      }
    })();
  }

  return bootstrapPromise;
}

export async function logout(): Promise<void> {
  await api.post("/auth/logout").catch(() => undefined);
  useAuthStore.getState().clearAuth();
}

api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as RetryableRequestConfig | undefined;
    const url = original?.url ?? "";

    if (
      !original ||
      error.response?.status !== 401 ||
      original._retry ||
      AUTH_PATHS.some((path) => url.includes(path))
    ) {
      return Promise.reject(error);
    }

    original._retry = true;

    try {
      const token = await refreshAccessToken();
      original.headers.Authorization = `Bearer ${token}`;
      return api(original);
    } catch (refreshError) {
      useAuthStore.getState().clearAuth();
      if (window.location.pathname !== "/login") {
        window.location.assign("/login");
      }
      return Promise.reject(refreshError);
    }
  },
);
