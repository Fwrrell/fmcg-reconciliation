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
import EntriPromoPage from "@/pages/promo/EntriPromoPage";
import ScanJobPage from "@/pages/promo/ScanJobPage";
import CurationPage from "@/pages/promo/CurationPage";
import EntriDetailPage from "@/pages/promo/EntriDetailPage";
import MasterPromoPage from "@/pages/promo/MasterPromoPage";
import ApprovalPage from "@/pages/admin/ApprovalPage";
import TeamPage from "@/pages/admin/TeamPage";
import PlatformUsersPage from "@/pages/platform/PlatformUsersPage";
import PlatformDivisionsPage from "@/pages/platform/PlatformDivisionsPage";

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

              <Route element={<RequireAction action="entri.write" />}>
                <Route path="/promo/entri" element={<EntriPromoPage />} />
                <Route path="/promo/scan/:jobId" element={<ScanJobPage />} />
                <Route path="/promo/kurasi/:jobId" element={<CurationPage />} />
              </Route>

              <Route element={<RequireAction action="monitoring.read" />}>
                <Route path="/promo/monitoring" element={<MonitoringPage />} />
                <Route path="/promo/entri/:id" element={<EntriDetailPage />} />
                <Route path="/promo/master" element={<MasterPromoPage />} />
              </Route>

              <Route element={<RequireAction action="approval.read" />}>
                <Route path="/approval" element={<ApprovalPage />} />
              </Route>

              <Route element={<RequireAction action="team.read" />}>
                <Route path="/tim" element={<TeamPage />} />
              </Route>

              <Route element={<RequireAction action="platform.read" />}>
                <Route path="/platform/pengguna" element={<PlatformUsersPage />} />
                <Route path="/platform/divisi" element={<PlatformDivisionsPage />} />
              </Route>
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
