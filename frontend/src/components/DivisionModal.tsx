import { useState } from "react";
import { AxiosError } from "axios";
import { SettleModal } from "@/components/ui/settle-modal";
import { api } from "@/services/api";
import { useAuthStore } from "@/store/useAuthStore";
import { cn } from "@/lib/utils";
import { Skeleton } from "./ui/skeleton";

function formatRole(role: string) {
  return role
    .toLowerCase()
    .replaceAll("_", " ")
    .replace(/^\w/, (char) => char.toUpperCase());
}

export default function DivisionModal() {
  const isOpen = useAuthStore((state) => state.isDivisionModalOpen);
  const closeDivisionModal = useAuthStore((state) => state.closeDivisionModal);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const setActiveDivision = useAuthStore((state) => state.setActiveDivision);

  const [loadingId, setLoadingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleClose = () => {
    setError(null);
    closeDivisionModal();
  };

  const handleSelect = async (divisionId: string) => {
    if (divisionId === activeDivisionId) {
      handleClose();
      return;
    }

    setLoadingId(divisionId);
    setError(null);

    try {
      const response = await api.post("/auth/switch-division", {
        division_id: divisionId,
      });

      setActiveDivision(
        response.data.access_token,
        response.data.active_division_id,
      );
      handleClose();
    } catch (err) {
      if (err instanceof AxiosError && err.response) {
        setError(
          err.response.data?.error?.message ||
            "Failed to switch division. Please try again.",
        );
      } else {
        setError(
          "The server is currently unreachable. Please check your connection.",
        );
      }
    } finally {
      setLoadingId(null);
    }
  };

  return (
    <SettleModal
      open={isOpen}
      onClose={handleClose}
      title="Pilih Divisi"
      description="Pilih divisi yang ingin dikerjakan."
      size="xl"
      closeOnBackdrop={loadingId === null}
    >
      {error && (
        <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-600">
          {error}
        </div>
      )}

      <div
        className="grid gap-3 sm:grid-cols-3"
        role="radiogroup"
        aria-label="Division"
      >
        {divisions.map((division) => {
          const isSelected = division.id === activeDivisionId;
          const isLoading = loadingId === division.id;

          return (
            <button
              key={division.id}
              type="button"
              role="radio"
              aria-checked={isSelected}
              disabled={loadingId !== null}
              onClick={() => handleSelect(division.id)}
              className={cn(
                "group relative rounded-2xl border-2 bg-white p-4 text-left transition-colors disabled:opacity-70",
                isSelected
                  ? "border-slate-900"
                  : "border-slate-200 hover:border-slate-300",
              )}
            >
              <div
                className={cn(
                  "absolute top-4 right-4 flex h-5 w-5 items-center justify-center rounded-full border-2",
                  isSelected ? "border-slate-900" : "border-slate-300",
                )}
              >
                {isSelected && (
                  <span className="h-2.5 w-2.5 rounded-full bg-slate-900" />
                )}
              </div>

              <p className="mt-7 text-sm font-medium text-slate-900">
                {isLoading ? (
                  <Skeleton className="h-4 w-32 rounded-full" />
                ) : (
                  <>{division.label}</>
                )}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                {isLoading ? (
                  <Skeleton className="h-4 w-28 rounded-full" />
                ) : (
                  <>
                    {division.code} · {formatRole(division.role)}
                  </>
                )}
              </p>
            </button>
          );
        })}
      </div>
    </SettleModal>
  );
}
