import { Navigate, Route, Routes } from "react-router-dom";
import AuthBootstrap from "@/components/AuthBootstrap";
import GuestRoute from "@/components/GuestRoute";
import ProtectedRoute from "@/components/ProtectedRoute";
import AppShell from "@/app/AppShell";
import NotificationsPage from "@/components/notifications/NotificationsPage";
import { RequireAction, RequireAdmin, RequireDivision } from "@/app/guards";
import LoginPage from "@/pages/LoginPage";
import AktivasiPage from "@/pages/AktivasiPage";
import SelectDivisionPage from "@/pages/SelectDivisionPage";
import DashboardPage from "@/pages/DashboardPage";
import MonitoringPage from "@/pages/MonitoringPage";
import ForbiddenPage from "@/pages/ForbiddenPage";
import NotFoundPage from "@/pages/NotFoundPage";
import EntriPromoPage from "@/pages/promo/EntriPromoPage";
import ScanJobPage from "@/pages/promo/ScanJobPage";
import CurationPage from "@/pages/promo/CurationPage";
import EntriDetailPage from "@/pages/promo/EntriDetailPage";
import ImportUploadPage from "@/pages/import/ImportUploadPage";
import ImportReviewPage from "@/pages/import/ImportReviewPage";
import MasterPromoListPage from "@/pages/master-promo/MasterPromoListPage";
import MasterPromoDetailPage from "@/pages/master-promo/MasterPromoDetailPage";
import LaporanPage from "@/pages/laporan/LaporanPage";
import ProfilPage from "@/pages/profil/ProfilPage";
import ApprovalPage from "@/pages/admin/ApprovalPage";
import TeamPage from "@/pages/admin/TeamPage";
import SupervisorDashboardPage from "@/pages/admin/SupervisorDashboardPage";
import DocumentViewerPage from "@/pages/admin/DocumentViewerPage";
import PlatformDashboardPage from "@/pages/platform/PlatformDashboardPage";
import PlatformUsersPage from "@/pages/platform/PlatformUsersPage";
import PlatformUserDetailPage from "@/pages/platform/PlatformUserDetailPage";
import PlatformDivisionsPage from "@/pages/platform/PlatformDivisionsPage";
import PlatformDivisionDetailPage from "@/pages/platform/PlatformDivisionDetailPage";
import PlatformTaxSettingsPage from "@/pages/platform/PlatformTaxSettingsPage";
import PlatformAuditPage from "@/pages/platform/PlatformAuditPage";
import PlatformSessionsPage from "@/pages/platform/PlatformSessionsPage";
import RealisasiListPage from "@/pages/realisasi/RealisasiListPage";
import RealisasiDetailPage from "@/pages/realisasi/RealisasiDetailPage";
import ClaimListPage from "@/pages/claim/ClaimListPage";
import ClaimDetailPage from "@/pages/claim/ClaimDetailPage";
import CnListPage from "@/pages/cn/CnListPage";
import CnDetailPage from "@/pages/cn/CnDetailPage";
import CnUsageListPage from "@/pages/cn/CnUsageListPage";
import CnUsageDetailPage from "@/pages/cn/CnUsageDetailPage";
import RekapProgramPage from "@/pages/rekap/RekapProgramPage";
import RekapAgingPage from "@/pages/rekap/RekapAgingPage";

export default function AppRouter() {
  return (
    <Routes>
      <Route element={<AuthBootstrap />}>
        <Route element={<GuestRoute />}>
          <Route path="/login" element={<LoginPage />} />
        </Route>
        <Route path="/aktivasi" element={<AktivasiPage />} />
        <Route path="/invite" element={<AktivasiPage />} />
        <Route path="/reset-password" element={<AktivasiPage />} />

        <Route element={<ProtectedRoute />}>
          <Route path="/pilih-divisi" element={<SelectDivisionPage />} />
          <Route path="/403" element={<ForbiddenPage />} />

          <Route element={<RequireDivision />}>
            <Route element={<AppShell />}>
              <Route index element={<DashboardPage />} />
              <Route path="/notifikasi" element={<NotificationsPage />} />
              <Route path="/profil" element={<ProfilPage />} />

              <Route element={<RequireAction action="entri.write" />}>
                <Route path="/promo/entri" element={<EntriPromoPage />} />
                <Route path="/promo/scan/:jobId" element={<ScanJobPage />} />
                <Route path="/promo/kurasi/:jobId" element={<CurationPage />} />
                <Route path="/import" element={<ImportUploadPage />} />
                <Route path="/import/:batchId" element={<ImportReviewPage />} />
              </Route>

              <Route element={<RequireAction action="monitoring.read" />}>
                <Route path="/promo/monitoring" element={<MonitoringPage />} />
                <Route path="/promo/entri/:id" element={<EntriDetailPage />} />
                <Route path="/realisasi" element={<RealisasiListPage />} />
                <Route path="/realisasi/:id" element={<RealisasiDetailPage />} />
                <Route path="/claim" element={<ClaimListPage />} />
                <Route path="/claim/:id" element={<ClaimDetailPage />} />
                <Route path="/rekap/program" element={<RekapProgramPage />} />
                <Route path="/rekap/aging" element={<RekapAgingPage />} />
                <Route path="/laporan" element={<LaporanPage />} />
                <Route path="/dokumen/:documentId" element={<DocumentViewerPage />} />
              </Route>

              <Route element={<RequireAction action="cn.read" />}>
                <Route path="/pembayaran/cn" element={<CnListPage jenis="CN" />} />
                <Route path="/pembayaran/tf" element={<CnListPage jenis="TF" />} />
                <Route path="/cn" element={<Navigate to="/pembayaran/cn" replace />} />
                <Route path="/cn/:id" element={<CnDetailPage />} />
                <Route path="/cn-terpakai" element={<CnUsageListPage />} />
                <Route path="/cn-terpakai/:id" element={<CnUsageDetailPage />} />
              </Route>

              <Route element={<RequireAction action="master.read" />}>
                <Route path="/promo/master" element={<MasterPromoListPage />} />
                <Route path="/promo/master/:id" element={<MasterPromoDetailPage />} />
              </Route>

              <Route element={<RequireAction action="approval.read" />}>
                <Route path="/approval" element={<ApprovalPage />} />
                <Route path="/admin-divisi" element={<SupervisorDashboardPage />} />
              </Route>

              <Route element={<RequireAction action="team.read" />}>
                <Route path="/tim" element={<TeamPage />} />
              </Route>

              <Route element={<RequireAdmin />}>
                <Route path="/platform" element={<PlatformDashboardPage />} />
                <Route path="/platform/pengguna" element={<PlatformUsersPage />} />
                <Route path="/platform/pengguna/:id" element={<PlatformUserDetailPage />} />
                <Route path="/platform/divisi" element={<PlatformDivisionsPage />} />
                <Route path="/platform/divisi/:id" element={<PlatformDivisionDetailPage />} />
                <Route path="/platform/pajak" element={<PlatformTaxSettingsPage />} />
                <Route path="/platform/audit" element={<PlatformAuditPage />} />
                <Route path="/platform/sesi" element={<PlatformSessionsPage />} />
              </Route>
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
