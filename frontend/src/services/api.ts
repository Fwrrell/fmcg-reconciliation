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

        // /auth/me resolves an active division for display only. Entry, job and
        // preview endpoints scope by the division stored on the user, so a fresh
        // session gets 403 until switch-division persists it.
        const activeDivisionId: string | null = data.active_division_id ?? null;
        let finalToken = token;
        if (activeDivisionId) {
          finalToken = await persistActiveDivision(activeDivisionId).catch(() => token);
        }

        useAuthStore.getState().setAuth(
          finalToken,
          data.user,
          data.divisions,
          activeDivisionId,
          data.must_change_password === true,
          data.user?.is_admin === true,
        );
      } catch {
        useAuthStore.getState().clearAuth();
      }
    })();
  }

  return bootstrapPromise;
}

export async function persistActiveDivision(divisionId: string): Promise<string> {
  const response = await api.post("/auth/switch-division", { division_id: divisionId });
  const token = response.data.access_token as string;
  useAuthStore.getState().setToken(token);
  return token;
}

export async function logout(): Promise<void> {
  await api.post("/auth/logout").catch(() => undefined);
  useAuthStore.getState().clearAuth();
}

export async function logoutAll(): Promise<void> {
  await api.post("/auth/logout-all").catch(() => undefined);
  useAuthStore.getState().clearAuth();
}

export interface InviteInfoResponse {
  user_id: string;
  email: string;
  full_name: string;
  kind: "INVITE" | "RESET";
}

export async function getInviteInfo(token: string): Promise<InviteInfoResponse> {
  const response = await api.get(`/auth/invite/${token}`);
  return response.data;
}

export interface AcceptInviteResponse {
  message: string;
  access_token: string;
  user: {
    id: string;
    username: string;
    full_name: string;
    status: string;
    is_admin: boolean;
  };
  divisions: {
    id: string;
    code: string;
    label: string;
    role: string;
  }[];
  active_division_id: string | null;
}

export async function acceptInvite(payload: { token: string; password: string }): Promise<AcceptInviteResponse> {
  const response = await api.post("/auth/invite/accept", payload);
  return response.data;
}

export async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  await api.post("/auth/password", {
    current_password: currentPassword,
    new_password: newPassword,
  });
  useAuthStore.getState().setMustChangePassword(false);
}

api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  const activeDiv = useAuthStore.getState().activeDivisionId;
  if (activeDiv && !config.headers["X-Division-Id"]) {
    config.headers["X-Division-Id"] = activeDiv;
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
