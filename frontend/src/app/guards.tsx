import { Navigate, Outlet } from "react-router-dom";
import { useAuthStore } from "@/store/useAuthStore";
import { can, canPlatform, roleFor, type Action } from "@/lib/permissions";

export function RequireDivision() {
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const isAdmin = useAuthStore((state) => state.isAdmin);

  if (!activeDivisionId && !isAdmin) {
    return <Navigate to={divisions.length > 0 ? "/pilih-divisi" : "/403"} replace />;
  }

  return <Outlet />;
}

export function RequireAction({ action }: { action: Action }) {
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const role = roleFor(divisions, activeDivisionId);

  if (!can(role, action)) {
    return <Navigate to="/403" replace />;
  }

  return <Outlet />;
}

/** Platform console: gated by the account flag, not by a division role. */
export function RequireAdmin() {
  const isAdmin = useAuthStore((state) => state.isAdmin);

  if (!canPlatform(isAdmin)) {
    return <Navigate to="/403" replace />;
  }

  return <Outlet />;
}

export function useRole() {
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  return roleFor(divisions, activeDivisionId);
}
