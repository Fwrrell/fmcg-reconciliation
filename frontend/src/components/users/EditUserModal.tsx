import { useEffect, useState } from "react";
import { Loader2, Save, Shield } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import {
  getUserDetail,
  listAllDivisions,
  updateUser,
  type DivisionItem,
  type PlatformUser,
} from "@/services/admin";
import { Button } from "@/components/ui/button";
import { DivisionRolePicker, type DivisionAssignment } from "./DivisionRolePicker";

export interface EditUserModalProps {
  open: boolean;
  user: PlatformUser | null;
  onClose: () => void;
  onSuccess?: () => void;
}

export function EditUserModal({
  open,
  user,
  onClose,
  onSuccess,
}: EditUserModalProps) {
  const [divisions, setDivisions] = useState<DivisionItem[]>([]);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [status, setStatus] = useState<string>("ACTIVE");
  const [isAdmin, setIsAdmin] = useState(false);
  const [assignments, setAssignments] = useState<DivisionAssignment[]>([]);

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load latest user details and divisions when modal opens
  useEffect(() => {
    if (!open || !user) return;
    let active = true;

    setFullName(user.full_name);
    setEmail(user.email || "");
    setStatus(user.status);
    setIsAdmin(Boolean(user.is_admin));
    setAssignments(
      (user.divisions || []).map((d) => ({
        division_id: d.id,
        role: d.role as "STAFF" | "ADMIN" | "SUPERADMIN",
      }))
    );
    setError(null);

    setLoading(true);
    Promise.all([
      listAllDivisions().catch(() => []),
      getUserDetail(user.id).catch(() => user),
    ])
      .then(([allDivs, detail]) => {
        if (!active) return;
        if (allDivs.length > 0) setDivisions(allDivs);
        if (detail) {
          setFullName(detail.full_name);
          setEmail(detail.email || "");
          setStatus(detail.status);
          setIsAdmin(Boolean(detail.is_admin));
          if (detail.divisions) {
            setAssignments(
              detail.divisions.map((d) => ({
                division_id: d.id,
                role: d.role as "STAFF" | "ADMIN" | "SUPERADMIN",
              }))
            );
          }
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [open, user]);

  const handleClose = () => {
    setError(null);
    onClose();
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!user) return;

    if (!fullName.trim()) {
      setError("Nama lengkap wajib diisi.");
      return;
    }

    setSaving(true);
    setError(null);

    try {
      await updateUser(user.id, {
        full_name: fullName.trim(),
        email: email.trim(),
        status,
        is_admin: isAdmin,
        divisions: isAdmin
          ? (assignments.length > 0 ? assignments.map((a) => ({ division_id: a.division_id, role: a.role })) : undefined)
          : assignments.map((a) => ({ division_id: a.division_id, role: a.role })),
      });

      onSuccess?.();
      handleClose();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Gagal menyimpan perubahan pengguna.";
      setError(msg);
    } finally {
      setSaving(false);
    }
  };

  return (
    <SettleModal
      open={open}
      onClose={handleClose}
      size="md"
      title={`Edit Pengguna: ${user?.username || ""}`}
      description="Perbarui informasi profil, status akses, atau penugasan divisi operasional."
      footer={
        <div className="flex w-full items-center justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={saving}
            onClick={handleClose}
          >
            Batal
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={saving || loading}
            onClick={() => void handleSubmit()}
            leftIcon={
              saving ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <Save className="size-3.5" />
              )
            }
          >
            {saving ? "Menyimpan..." : "Simpan Perubahan"}
          </Button>
        </div>
      }
    >
      {loading ? (
        <div className="flex items-center justify-center py-12 text-xs text-neutral-500">
          <Loader2 className="size-5 animate-spin mr-2" />
          Memuat data pengguna...
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4 pt-1">
          {error && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300"
            >
              {error}
            </div>
          )}

          {/* Nama Lengkap */}
          <div>
            <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
              Nama Lengkap <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-900 outline-none transition-colors focus:border-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
            />
          </div>

          {/* Email */}
          <div>
            <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
              Email
            </label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-900 outline-none transition-colors focus:border-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
            />
          </div>

          {/* Status Akun & Superadmin Flag */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
                Status Akun
              </label>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value)}
                className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-900 outline-none transition-colors focus:border-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
              >
                <option value="ACTIVE">ACTIVE</option>
                <option value="SUSPENDED">SUSPENDED</option>
                <option value="INVITED">INVITED</option>
                <option value="LOCKED">LOCKED</option>
              </select>
            </div>

            <div className="flex flex-col justify-end pb-1.5">
              <label className="flex items-center gap-2 cursor-pointer text-xs font-medium text-neutral-700 dark:text-neutral-300 select-none">
                <input
                  type="checkbox"
                  checked={isAdmin}
                  onChange={(e) => setIsAdmin(e.target.checked)}
                  className="size-4 rounded border-neutral-300 text-neutral-900 focus:ring-neutral-900 dark:border-neutral-700 dark:bg-neutral-900"
                />
                <span className="flex items-center gap-1">
                  <Shield className="size-3.5 text-amber-500" />
                  Superadmin Platform
                </span>
              </label>
            </div>
          </div>

          {/* Penugasan Divisi */}
          {isAdmin ? (
            <div className="rounded-lg border border-neutral-200 bg-neutral-50 p-3 text-xs text-neutral-600 dark:border-neutral-800 dark:bg-neutral-900/50 dark:text-neutral-400">
              <span className="font-semibold text-neutral-900 dark:text-neutral-100">Superadmin:</span> Memiliki akses global tanpa batasan divisi spesifik.
            </div>
          ) : (
            <div className="border-t border-neutral-100 pt-3 dark:border-neutral-800/80">
              <DivisionRolePicker
                divisions={divisions}
                assignments={assignments}
                onChange={setAssignments}
                defaultRole="STAFF"
              />
            </div>
          )}
        </form>
      )}
    </SettleModal>
  );
}
