import { Route, Routes } from "react-router-dom";
import AuthBootstrap from "@/components/AuthBootstrap";
import GuestRoute from "@/components/GuestRoute";
import ProtectedRoute from "@/components/ProtectedRoute";
import AppShell from "@/app/AppShell";
import NotificationsPage from "@/components/notifications/NotificationsPage";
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
import MasterPromoListPage from "@/pages/master-promo/MasterPromoListPage";
import MasterPromoDetailPage from "@/pages/master-promo/MasterPromoDetailPage";
import MasterPromoNewPage from "@/pages/master-promo/MasterPromoNewPage";
import LaporanPage from "@/pages/laporan/LaporanPage";
import ProfilPage from "@/pages/profil/ProfilPage";
import ApprovalPage from "@/pages/admin/ApprovalPage";
import TeamPage from "@/pages/admin/TeamPage";
import TeamInvitePage from "@/pages/admin/TeamInvitePage";
import TeamMemberPage from "@/pages/admin/TeamMemberPage";
import DivisionSettingsPage from "@/pages/admin/DivisionSettingsPage";
import DivisionAuditPage from "@/pages/admin/DivisionAuditPage";
import SupervisorDashboardPage from "@/pages/admin/SupervisorDashboardPage";
import JobHistoryPage from "@/pages/admin/JobHistoryPage";
import DocumentViewerPage from "@/pages/admin/DocumentViewerPage";
import PlatformDashboardPage from "@/pages/platform/PlatformDashboardPage";
import PlatformUsersPage from "@/pages/platform/PlatformUsersPage";
import PlatformUserDetailPage from "@/pages/platform/PlatformUserDetailPage";
import PlatformUserCreatePage from "@/pages/platform/PlatformUserCreatePage";
import PlatformDivisionsPage from "@/pages/platform/PlatformDivisionsPage";
import PlatformDivisionDetailPage from "@/pages/platform/PlatformDivisionDetailPage";
import PlatformMasterPromoPage from "@/pages/platform/PlatformMasterPromoPage";
import PlatformAuditPage from "@/pages/platform/PlatformAuditPage";
import PlatformSessionsPage from "@/pages/platform/PlatformSessionsPage";
import PlatformSettingsPage from "@/pages/platform/PlatformSettingsPage";
import PlatformJobsPage from "@/pages/platform/PlatformJobsPage";
import PlatformStatusPage from "@/pages/platform/PlatformStatusPage";
import RoadmapPage from "@/pages/roadmap/RoadmapPage";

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
              <Route path="/notifikasi" element={<NotificationsPage />} />
              <Route path="/rencana" element={<RoadmapPage />} />
              <Route path="/profil" element={<ProfilPage />} />

              <Route element={<RequireAction action="entri.write" />}>
                <Route path="/promo/entri" element={<EntriPromoPage />} />
                <Route path="/promo/scan/:jobId" element={<ScanJobPage />} />
                <Route path="/promo/kurasi/:jobId" element={<CurationPage />} />
                <Route path="/promo/jobs" element={<JobHistoryPage />} />
              </Route>

              <Route element={<RequireAction action="monitoring.read" />}>
                <Route path="/promo/monitoring" element={<MonitoringPage />} />
                <Route path="/promo/entri/:id" element={<EntriDetailPage />} />
                <Route path="/laporan" element={<LaporanPage />} />
                <Route path="/dokumen/:documentId" element={<DocumentViewerPage />} />
              </Route>

              <Route element={<RequireAction action="master.read" />}>
                <Route path="/promo/master" element={<MasterPromoListPage />} />
                <Route path="/promo/master/:id" element={<MasterPromoDetailPage />} />
                <Route element={<RequireAction action="master.write" />}>
                  <Route path="/promo/master/baru" element={<MasterPromoNewPage />} />
                </Route>
              </Route>

              <Route element={<RequireAction action="approval.read" />}>
                <Route path="/approval" element={<ApprovalPage />} />
                <Route path="/admin-divisi" element={<SupervisorDashboardPage />} />
              </Route>

              <Route element={<RequireAction action="team.read" />}>
                <Route path="/tim" element={<TeamPage />} />
                <Route path="/tim/:id" element={<TeamMemberPage />} />
                <Route element={<RequireAction action="team.write" />}>
                  <Route path="/tim/undang" element={<TeamInvitePage />} />
                  <Route path="/tim/divisi" element={<DivisionSettingsPage />} />
                </Route>
              </Route>

              <Route element={<RequireAction action="audit.read" />}>
                <Route path="/audit" element={<DivisionAuditPage />} />
              </Route>

              <Route element={<RequireAction action="platform.read" />}>
                <Route path="/platform" element={<PlatformDashboardPage />} />
                <Route path="/platform/pengguna" element={<PlatformUsersPage />} />
                <Route path="/platform/pengguna/baru" element={<PlatformUserCreatePage />} />
                <Route path="/platform/pengguna/:id" element={<PlatformUserDetailPage />} />
                <Route path="/platform/divisi" element={<PlatformDivisionsPage />} />
                <Route path="/platform/divisi/:id" element={<PlatformDivisionDetailPage />} />
                <Route path="/platform/master-promo" element={<PlatformMasterPromoPage />} />
                <Route path="/platform/audit" element={<PlatformAuditPage />} />
                <Route path="/platform/sesi" element={<PlatformSessionsPage />} />
                <Route path="/platform/pengaturan" element={<PlatformSettingsPage />} />
                <Route path="/platform/jobs" element={<PlatformJobsPage />} />
                <Route path="/platform/status" element={<PlatformStatusPage />} />
              </Route>
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
