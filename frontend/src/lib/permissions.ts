import type { Division } from "@/store/useAuthStore";

export type Role =
  | "STAFF"
  | "ADMIN"
  | "SUPERADMIN"
  | "DIVISION_ADMIN"
  | "APPROVER"
  | "FINANCE_STAFF"
  | "AUDITOR"
  | "NONE";

export type Action =
  | "entri.write"
  | "monitoring.read"
  | "master.read"
  | "master.write"
  | "approval.read"
  | "approval.write"
  | "team.read"
  | "team.write"
  | "audit.read"
  | "cn.read"
  | "cn.write"
  | "cn.approve"
  | "cn.usage"
  | "cn.export"
  | "realisasi.read"
  | "realisasi.write"
  | "realisasi.approve"
  | "realisasi.export"
  | "claim.read"
  | "claim.write"
  | "claim.approve"
  | "claim.principal"
  | "claim.allocate"
  | "claim.export"
  | "rekap.read"
  | "rekap.export";

export const ROLE_OPTIONS = [
  { value: "STAFF", label: "Staff" },
  { value: "ADMIN", label: "Admin" },
  { value: "SUPERADMIN", label: "Superadmin" },
] as const;

export const ROLE_LABEL: Record<string, string> = {
  STAFF: "Staff",
  ADMIN: "Admin",
  SUPERADMIN: "Superadmin",
  FINANCE_STAFF: "Staff",
  APPROVER: "Admin",
  DIVISION_ADMIN: "Admin",
  AUDITOR: "Staff",
};

const MATRIX: Record<Role, Action[]> = {
  STAFF: [
    "entri.write",
    "monitoring.read",
    "master.read",
    "cn.read",
    "cn.write",
    "cn.usage",
    "cn.export",
    "realisasi.read",
    "realisasi.write",
    "realisasi.export",
    "claim.read",
    "claim.write",
    "claim.principal",
    "claim.allocate",
    "claim.export",
    "rekap.read",
  ],
  ADMIN: [
    "entri.write",
    "monitoring.read",
    "master.read",
    "master.write",
    "approval.read",
    "approval.write",
    "team.read",
    "team.write",
    "audit.read",
    "cn.read",
    "cn.write",
    "cn.approve",
    "cn.usage",
    "cn.export",
    "realisasi.read",
    "realisasi.write",
    "realisasi.approve",
    "realisasi.export",
    "claim.read",
    "claim.write",
    "claim.approve",
    "claim.principal",
    "claim.allocate",
    "claim.export",
    "rekap.read",
    "rekap.export",
  ],
  SUPERADMIN: [
    "entri.write",
    "monitoring.read",
    "master.read",
    "master.write",
    "approval.read",
    "approval.write",
    "team.read",
    "team.write",
    "audit.read",
    "cn.read",
    "cn.write",
    "cn.approve",
    "cn.usage",
    "cn.export",
    "realisasi.read",
    "realisasi.write",
    "realisasi.approve",
    "realisasi.export",
    "claim.read",
    "claim.write",
    "claim.approve",
    "claim.principal",
    "claim.allocate",
    "claim.export",
    "rekap.read",
    "rekap.export",
  ],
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
    "cn.read",
    "cn.write",
    "cn.approve",
    "cn.usage",
    "cn.export",
    "realisasi.read",
    "realisasi.write",
    "realisasi.approve",
    "realisasi.export",
    "claim.read",
    "claim.write",
    "claim.approve",
    "claim.principal",
    "claim.allocate",
    "claim.export",
    "rekap.read",
    "rekap.export",
  ],
  APPROVER: [
    "monitoring.read",
    "master.read",
    "approval.read",
    "approval.write",
    "audit.read",
    "cn.read",
    "cn.approve",
    "cn.usage",
    "cn.export",
    "realisasi.read",
    "realisasi.approve",
    "realisasi.export",
    "claim.read",
    "claim.approve",
    "claim.export",
    "rekap.read",
  ],
  FINANCE_STAFF: [
    "entri.write",
    "monitoring.read",
    "master.read",
    "cn.read",
    "cn.write",
    "cn.usage",
    "cn.export",
    "realisasi.read",
    "realisasi.write",
    "realisasi.export",
    "claim.read",
    "claim.write",
    "claim.principal",
    "claim.allocate",
    "claim.export",
    "rekap.read",
  ],
  AUDITOR: [
    "monitoring.read",
    "master.read",
    "audit.read",
    "cn.read",
    "cn.usage",
    "cn.export",
    "realisasi.read",
    "realisasi.export",
    "claim.read",
    "claim.export",
    "rekap.read",
  ],
  NONE: [],
};

export function roleFor(divisions: Division[], activeDivisionId: string | null): Role {
  const active = divisions.find((division) => division.id === activeDivisionId);
  const rawRole = (active?.role || "").toUpperCase();

  if (rawRole === "SUPERADMIN") return "SUPERADMIN";
  if (rawRole === "ADMIN" || rawRole === "DIVISION_ADMIN" || rawRole === "APPROVER") return "ADMIN";
  if (rawRole === "STAFF" || rawRole === "FINANCE_STAFF" || rawRole === "AUDITOR") return "STAFF";

  return "NONE";
}

export function can(role: Role, action: Action): boolean {
  return MATRIX[role]?.includes(action) ?? false;
}

/**
 * Platform screens are not a division role: a division admin runs one division
 * and must not reach the cross-division console. Only the is_admin flag does.
 */
export function canPlatform(isAdmin: boolean): boolean {
  return isAdmin === true;
}
