import { useState } from "react";
import { AxiosError } from "axios";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Skeleton } from "@/components/easyui/skeleton";
import { api } from "@/services/api";
import { useAuthStore } from "@/store/useAuthStore";
import { cn } from "@/lib/utils";
import { ROLE_LABEL } from "@/lib/permissions";

function formatRole(role: string) {
  return ROLE_LABEL[role] ?? role;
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
            "Gagal berpindah divisi. Silakan coba lagi.",
        );
      } else {
        setError(
          "Server tidak dapat dijangkau. Periksa koneksi Anda.",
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
      description="Pilih divisi yang ingin dikerjakan saat ini."
      size="xl"
      closeOnBackdrop={loadingId === null}
    >
      {error && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300">
          {error}
        </div>
      )}

      <div
        className="grid gap-3 sm:grid-cols-3"
        role="radiogroup"
        aria-label="Pilihan Divisi"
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
                "group relative rounded-2xl border-2 p-4 text-left transition-all duration-150 cursor-pointer disabled:opacity-70",
                isSelected
                  ? "border-primary bg-primary/5"
                  : "border-neutral-200 bg-white hover:border-neutral-300 dark:border-neutral-800 dark:bg-neutral-900/50 dark:hover:border-neutral-700",
              )}
            >
              <div
                className={cn(
                  "absolute top-4 right-4 flex h-5 w-5 items-center justify-center rounded-full border-2 transition-colors",
                  isSelected
                    ? "border-primary"
                    : "border-neutral-300 dark:border-neutral-700",
                )}
              >
                {isSelected && (
                  <span className="h-2.5 w-2.5 rounded-full bg-primary" />
                )}
              </div>

              <div className="mt-6">
                <p className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
                  {isLoading ? (
                    <Skeleton className="h-4 w-32 rounded-full" />
                  ) : (
                    division.label
                  )}
                </p>
                <p className="mt-1 text-xs text-neutral-500">
                  {isLoading ? (
                    <Skeleton className="h-3 w-28 rounded-full mt-1" />
                  ) : (
                    `${division.code} · ${formatRole(division.role)}`
                  )}
                </p>
              </div>
            </button>
          );
        })}
      </div>
    </SettleModal>
  );
}
