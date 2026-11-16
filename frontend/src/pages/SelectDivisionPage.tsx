import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { api } from "@/services/api";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

const ROLE_LABEL: Record<string, string> = {
  DIVISION_ADMIN: "Admin divisi",
  APPROVER: "Approver",
  FINANCE_STAFF: "Staff accounting",
  AUDITOR: "Auditor",
};

export default function SelectDivisionPage() {
  const navigate = useNavigate();
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const setActiveDivision = useAuthStore((state) => state.setActiveDivision);

  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSelect = async (divisionId: string) => {
    setBusyId(divisionId);
    setError(null);
    try {
      const response = await api.post("/auth/switch-division", { division_id: divisionId });
      setActiveDivision(response.data.access_token, response.data.active_division_id);
      navigate("/", { replace: true });
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal memilih divisi."));
    } finally {
      setBusyId(null);
    }
  };

  if (divisions.length === 0) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-ground px-5">
        <div className="max-w-[440px] rounded-xl bg-panel p-6 text-center shadow-[var(--shadow-card)]">
          <h1 className="text-base text-ink-12">Akun Anda belum punya divisi</h1>
          <p className="mt-1 text-sm text-ink-11">Hubungi admin untuk mendapatkan akses divisi.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-dvh items-center justify-center bg-ground px-5 py-12">
      <div className="w-full max-w-[720px]">
        <h1 className="text-xl text-ink-12">Pilih divisi aktif</h1>
        <p className="mt-1 text-sm text-ink-11">Divisi aktif menentukan data yang Anda lihat dan aksi yang tersedia.</p>

        {error && (
          <p role="alert" className="mt-4 rounded-lg bg-[var(--status-rejected-tint)] px-3 py-2 text-xs text-[var(--status-rejected-text)]">
            {error}
          </p>
        )}

        <div className="mt-5 grid gap-3 sm:grid-cols-2" role="radiogroup" aria-label="Pilih divisi">
          {divisions.map((division) => {
            const selected = division.id === activeDivisionId;
            return (
              <button
                key={division.id}
                type="button"
                role="radio"
                aria-checked={selected}
                disabled={busyId !== null}
                onClick={() => void handleSelect(division.id)}
                className={`flex items-center justify-between rounded-xl bg-panel p-4 text-left shadow-[var(--shadow-card)] transition-colors hover:bg-ink-2 focus-ring disabled:opacity-60 ${
                  selected ? "ring-2 ring-[var(--focus-ring)]" : ""
                }`}
              >
                <span>
                  <span className="block text-sm text-ink-12">{division.label}</span>
                  <span className="mt-0.5 block text-xs text-ink-11">
                    {division.code} · {ROLE_LABEL[division.role] ?? division.role}
                  </span>
                </span>
                {busyId === division.id && <Loader2 className="size-4 animate-spin text-ink-10" />}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
