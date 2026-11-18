import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeftRight, Boxes, Download, LayoutList, Loader2, LogOut, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import DivisionModal from "@/components/DivisionModal";
import { logout } from "@/services/api";
import { downloadPromoExport, getApiErrorMessage } from "@/services/promo";
import { useAuthStore } from "@/store/useAuthStore";
import { usePromoStore } from "@/store/usePromoStore";
import EntriPromoModal from "@/components/EntriPromoModal";

function App() {
  const navigate = useNavigate();
  const user = useAuthStore((state) => state.user);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const openDivisionModal = useAuthStore((state) => state.openDivisionModal);
  const openEntriPromoModal = usePromoStore(
    (state) => state.openEntriPromoModal,
  );

  const activeDivision = divisions.find(
    (division) => division.id === activeDivisionId,
  );

  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const handleExport = async () => {
    if (!activeDivisionId) return;

    setExporting(true);
    setExportError(null);

    try {
      await downloadPromoExport(activeDivisionId);
    } catch (error) {
      setExportError(getApiErrorMessage(error, "Gagal membuat file export."));
    } finally {
      setExporting(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-white">
              <Boxes className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900">
                FMCG Reconciliation
              </p>
              <p className="text-xs text-slate-500">
                Data reconciliation workspace
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {divisions.length > 1 && (
              <Button
                variant="outline"
                size="sm"
                onClick={openDivisionModal}
                aria-label="Switch division"
                title="Switch division"
                className="px-2 sm:px-3"
                leftIcon={<ArrowLeftRight className="h-3.5 w-3.5" />}
              >
                <span className="hidden sm:inline">Switch division</span>
              </Button>
            )}
            <Button
              variant="outline"
              size="sm"
              onClick={handleLogout}
              leftIcon={<LogOut className="h-3.5 w-3.5" />}
            >
              Sign out
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-10">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Welcome, {user?.full_name || user?.username || "User"}
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Active division: {activeDivision?.label || "No division assigned"}
          {activeDivision ? ` (${activeDivision.code})` : ""}
        </p>

        <div className="mt-8 rounded-xl border border-slate-200 bg-white p-6">
          <p className="text-sm text-slate-500">
            Reconciliation dashboard will be implemented here.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-2">
            <Button
              variant="primary"
              size="sm"
              onClick={openEntriPromoModal}
              aria-label="Entri Promo"
              title="Entri Promo"
              className="px-2 sm:px-3"
              leftIcon={<Plus className="h-3.5 w-3.5" />}
            >
              <span className="hidden sm:inline">Entri Promo</span>
            </Button>

            <Button
              variant="outline"
              size="sm"
              onClick={() => navigate("/promo/monitoring")}
              leftIcon={<LayoutList className="h-3.5 w-3.5" />}
            >
              Monitoring
            </Button>

            <Button
              variant="outline"
              size="sm"
              onClick={handleExport}
              disabled={!activeDivisionId || exporting}
              leftIcon={
                exporting ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Download className="h-3.5 w-3.5" />
                )
              }
            >
              {exporting ? "Menyiapkan..." : "Export Master Promo"}
            </Button>
          </div>

          {exportError && (
            <p className="mt-3 text-xs text-rose-600">{exportError}</p>
          )}
        </div>
      </main>

      <DivisionModal />
      <EntriPromoModal />
    </div>
  );
}

export default App;
