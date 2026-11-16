import type { Division } from "@/store/useAuthStore";

export type Role = "DIVISION_ADMIN" | "APPROVER" | "FINANCE_STAFF" | "AUDITOR" | "NONE";

export type Action =
  | "entri.write"
  | "monitoring.read"
  | "master.read"
  | "master.write"
  | "approval.read"
  | "approval.write"
  | "team.read"
  | "team.write"
  | "audit.read";

const MATRIX: Record<Role, Action[]> = {
  DIVISION_ADMIN: [
    "entri.write",
    "monitoring.read",
    "master.read",
    "master.write",
    "approval.read",
    "approval.write",
    "team.read",
    "team.write",
    "audit.read",
  ],
  APPROVER: ["monitoring.read", "master.read", "approval.read", "approval.write", "audit.read"],
  FINANCE_STAFF: ["entri.write", "monitoring.read", "master.read"],
  AUDITOR: ["monitoring.read", "master.read", "audit.read"],
  NONE: [],
};

export function roleFor(divisions: Division[], activeDivisionId: string | null): Role {
  const active = divisions.find((division) => division.id === activeDivisionId);
  const role = active?.role;
  if (role === "DIVISION_ADMIN" || role === "APPROVER" || role === "FINANCE_STAFF" || role === "AUDITOR") {
    return role;
  }
  return "NONE";
}

export function can(role: Role, action: Action): boolean {
  return MATRIX[role].includes(action);
}

/**
 * Platform screens are not a division role: a division admin runs one division
 * and must not reach the cross-division console. Only the is_admin flag does.
 */
export function canPlatform(isAdmin: boolean): boolean {
  return isAdmin === true;
}
