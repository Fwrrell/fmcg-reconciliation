import { api } from "@/services/api";

export interface DivisionItem {
  id: string;
  code: string;
  label: string;
  principal: string;
  sort_order: number;
  is_active: boolean;
}

export interface CreateDivisionPayload {
  code: string;
  label: string;
  principal?: string;
  sort_order?: number;
  is_active?: boolean;
}

export interface UserDivisionAssignment {
  id: string;
  code: string;
  label: string;
  principal?: string;
  role: string;
}

export interface PlatformUser {
  id: string;
  username: string;
  email: string;
  full_name: string;
  status: "ACTIVE" | "SUSPENDED" | "INVITED" | "LOCKED";
  is_admin: boolean;
  must_change_password: boolean;
  last_division_id: string | null;
  divisions: UserDivisionAssignment[];
}

export interface AuditEventItem {
  id: number;
  ts: string;
  event_type: string;
  outcome: string;
  actor: string;
  ip: string;
  user_agent: string;
  detail: Record<string, unknown>;
}

export interface SessionItem {
  id: string;
  user_id: string;
  user_name: string;
  ip: string;
  user_agent: string;
  created_at: string;
  last_used_at: string | null;
  is_active: boolean;
  revoked_at?: string | null;
}

export interface ListUsersParams {
  q?: string;
  division_id?: string;
  status?: string;
  page?: number;
  size?: number;
}

export interface ListUsersResponse {
  data: PlatformUser[];
  meta: {
    page: number;
    size: number;
    total: number;
  };
}

export interface CreateUserPayload {
  username: string;
  email?: string;
  full_name: string;
  division_id?: string;
  role?: string;
  is_admin?: boolean;
  divisions?: { division_id: string; role: string }[];
}

export interface CreateUserResponse {
  message: string;
  data: PlatformUser;
  invite_token?: string;
  invite_url?: string;
}

export interface ResetPasswordResponse {
  message: string;
  reset_token: string;
  reset_url: string;
  expires_in: number;
}

export interface UpdateUserPayload {
  full_name?: string;
  email?: string;
  status?: string;
  is_admin?: boolean;
  password?: string;
  divisions?: { division_id: string; role: string }[];
}

export async function listUsers(params?: ListUsersParams): Promise<ListUsersResponse> {
  const response = await api.get("/admin/users", { params });
  return response.data;
}

export async function createUser(payload: CreateUserPayload): Promise<CreateUserResponse> {
  const response = await api.post("/admin/users", payload);
  return response.data;
}

export async function resetUserPassword(userId: string): Promise<ResetPasswordResponse> {
  const response = await api.post(`/admin/users/${userId}/reset-password`);
  return response.data;
}

export async function getUserDetail(userId: string): Promise<PlatformUser> {
  const response = await api.get(`/admin/users/${userId}`);
  return response.data.data;
}

export async function updateUser(
  userId: string,
  payload: UpdateUserPayload
): Promise<{ message: string; data: PlatformUser }> {
  const response = await api.patch(`/admin/users/${userId}`, payload);
  return response.data;
}

export async function unlockUser(userId: string): Promise<{ message: string }> {
  const response = await api.post(`/admin/users/${userId}/unlock`);
  return response.data;
}

export async function listAllDivisions(): Promise<DivisionItem[]> {
  const response = await api.get("/divisions");
  return response.data.data;
}

export async function createDivision(
  payload: CreateDivisionPayload
): Promise<{ message: string; data: DivisionItem }> {
  const response = await api.post("/divisions", payload);
  return response.data;
}

export async function getDivision(divisionId: string): Promise<DivisionItem> {
  const response = await api.get(`/divisions/${divisionId}`);
  return response.data.data;
}

export async function updateDivision(
  divisionId: string,
  payload: { label?: string; principal?: string; sort_order?: number; is_active?: boolean }
): Promise<{ message: string; data: DivisionItem }> {
  const response = await api.patch(`/divisions/${divisionId}`, payload);
  return response.data;
}

export async function listAuditEvents(params?: {
  page?: number;
  size?: number;
  event_type?: string;
}): Promise<{ data: AuditEventItem[]; meta: { page: number; size: number; total: number } }> {
  const response = await api.get("/admin/audit-events", { params });
  return response.data;
}

export async function listPlatformSessions(): Promise<SessionItem[]> {
  const response = await api.get("/auth/sessions", { params: { scope: "platform" } });
  return response.data.data;
}

export async function revokeSession(sessionId: string): Promise<void> {
  await api.delete(`/auth/sessions/${sessionId}`);
}
