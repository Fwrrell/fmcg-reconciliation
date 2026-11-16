import { Route, Routes } from "react-router-dom";
import AuthBootstrap from "@/components/AuthBootstrap";
import GuestRoute from "@/components/GuestRoute";
import ProtectedRoute from "@/components/ProtectedRoute";
import AppShell from "@/app/AppShell";
import { RequireAction, RequireDivision } from "@/app/guards";
import LoginPage from "@/pages/LoginPage";
import SelectDivisionPage from "@/pages/SelectDivisionPage";
import DashboardPage from "@/pages/DashboardPage";
import MonitoringPage from "@/pages/MonitoringPage";
import ForbiddenPage from "@/pages/ForbiddenPage";
import NotFoundPage from "@/pages/NotFoundPage";

export default function AppRouter() {
  return (
    <Routes>
      <Route element={<AuthBootstrap />}>
        <Route element={<GuestRoute />}>
          <Route path="/login" element={<LoginPage />} />
        </Route>

        <Route element={<ProtectedRoute />}>
          <Route path="/pilih-divisi" element={<SelectDivisionPage />} />
          <Route path="/403" element={<ForbiddenPage />} />

          <Route element={<RequireDivision />}>
            <Route element={<AppShell />}>
              <Route index element={<DashboardPage />} />
              <Route element={<RequireAction action="monitoring.read" />}>
                <Route path="/promo/monitoring" element={<MonitoringPage />} />
              </Route>
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
