import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Check, Copy, KeyRound, Loader2, Pencil, Plus, Trash2, Unlock, UserCog, X } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import {
  getUserDetail,
  listAllDivisions,
  resetUserPassword,
  unlockUser,
  updateUser,
  type DivisionItem,
  type PlatformUser,
  type ResetPasswordResponse,
  type UserDivisionAssignment,
} from "@/services/admin";
import { ROLE_LABEL, ROLE_OPTIONS } from "@/lib/permissions";
import { BTN_GHOST, BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL, PlatformTable, type PlatformColumn } from "./platform-ui";

const ROLE_COLUMNS: PlatformColumn<UserDivisionAssignment>[] = [
  { key: "code", header: "Kode", cell: (row) => <span className="font-mono text-xs font-semibold">{row.code}</span> },
  { key: "label", header: "Nama Divisi", cell: (row) => row.label },
  { key: "principal", header: "Principal", cell: (row) => row.principal || "–" },
  {
    key: "role",
    header: "Peran",
    cell: (row) => (
      <span className="inline-flex rounded bg-ink-3 px-2 py-0.5 text-xs font-medium text-ink-12">
        {ROLE_LABEL[row.role] ?? row.role}
      </span>
    ),
  },
];

export default function PlatformUserDetailPage() {
  const { id } = useParams<{ id: string }>();

  const [user, setUser] = useState<PlatformUser | null>(null);
  const [allDivisions, setAllDivisions] = useState<DivisionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  // Edit User modal state
  const [isEditing, setIsEditing] = useState(false);
  const [editFullName, setEditFullName] = useState("");
  const [editEmail, setEditEmail] = useState("");
  const [editStatus, setEditStatus] = useState("ACTIVE");
  const [editIsAdmin, setEditIsAdmin] = useState(false);
  const [editDivisions, setEditDivisions] = useState<{ division_id: string; role: string }[]>([]);

  // Reset Password state
  const [resetModalData, setResetModalData] = useState<ResetPasswordResponse | null>(null);
  const [resetCopied, setResetCopied] = useState(false);
  const [busy, setBusy] = useState(false);

  const loadUser = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const data = await getUserDetail(id);
      setUser(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat pengguna.");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void loadUser();
    void listAllDivisions().then(setAllDivisions).catch(() => {});
  }, [loadUser]);

  const openEditModal = () => {
    if (!user) return;
    setEditFullName(user.full_name);
    setEditEmail(user.email);
    setEditStatus(user.status);
    setEditIsAdmin(user.is_admin);
    setEditDivisions(
      (user.divisions || []).map((d) => ({
        division_id: d.id,
        role: d.role,
      }))
    );
    setIsEditing(true);
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    setBusy(true);
    setActionSuccess(null);
    setError(null);
    try {
      await updateUser(user.id, {
        full_name: editFullName.trim(),
        email: editEmail.trim(),
        status: editStatus,
        is_admin: editIsAdmin,
        divisions: editDivisions,
      });
      setActionSuccess("Data pengguna berhasil diperbarui.");
      setIsEditing(false);
      await loadUser();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memperbarui pengguna.");
    } finally {
      setBusy(false);
    }
  };

  const addDivisionToEdit = () => {
    const availableDiv = allDivisions.find(
      (d) => !editDivisions.some((item) => item.division_id === d.id)
    );
    if (availableDiv) {
      setEditDivisions([...editDivisions, { division_id: availableDiv.id, role: "STAFF" }]);
    } else if (allDivisions.length > 0) {
      setEditDivisions([...editDivisions, { division_id: allDivisions[0].id, role: "STAFF" }]);
    }
  };

  const removeDivisionFromEdit = (index: number) => {
    setEditDivisions(editDivisions.filter((_, i) => i !== index));
  };

  const updateDivisionInEdit = (index: number, field: "division_id" | "role", value: string) => {
    setEditDivisions(
      editDivisions.map((item, i) => (i === index ? { ...item, [field]: value } : item))
    );
  };

  const handleToggleStatus = async () => {
    if (!user) return;
    const nextStatus = user.status === "ACTIVE" ? "SUSPENDED" : "ACTIVE";
    setBusy(true);
    setActionSuccess(null);
    try {
      await updateUser(user.id, { status: nextStatus });
      setActionSuccess(`Status akun berhasil diubah menjadi ${nextStatus}.`);
      await loadUser();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mengubah status akun.");
    } finally {
      setBusy(false);
    }
  };

  const handleUnlock = async () => {
    if (!user) return;
    setBusy(true);
    setActionSuccess(null);
    try {
      await unlockUser(user.id);
      setActionSuccess("Akun berhasil dibuka (lockout direset).");
      await loadUser();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membuka akun.");
    } finally {
      setBusy(false);
    }
  };

  const handleTriggerResetPassword = async () => {
    if (!user) return;
    if (!window.confirm(`Yakin ingin mereset kata sandi untuk ${user.full_name}? Seluruh sesi aktif pengguna ini akan langsung dicabut demi keamanan.`)) {
      return;
    }
    setBusy(true);
    setActionSuccess(null);
    setError(null);
    try {
      const res = await resetUserPassword(user.id);
      setResetModalData(res);
      setActionSuccess("Tautan reset kata sandi berhasil dibuat. Seluruh sesi aktif pengguna telah dicabut.");
      await loadUser();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membuat tautan reset password.");
    } finally {
      setBusy(false);
    }
  };

  const handleCopyResetLink = async () => {
    if (!resetModalData) return;
    const fullUrl = `${window.location.origin}${resetModalData.reset_url}`;
    await navigator.clipboard.writeText(fullUrl);
    setResetCopied(true);
    setTimeout(() => setResetCopied(false), 2500);
  };

  return (
    <div>
      <Link
        to="/platform/pengguna"
        className="mb-3 inline-flex h-6 items-center gap-1.5 rounded-sm text-xs text-ink-11 transition-colors hover:text-ink-12 focus-ring"
      >
        <ArrowLeft className="size-3.5" aria-hidden="true" />
        Kembali ke daftar pengguna
      </Link>

      <PageHeader
        title={user?.full_name || "Detail Pengguna"}
        description={`Username: ${user?.username ?? "—"} • ID: ${id ?? "—"}`}
        actions={
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={openEditModal}
              className={BTN_PRIMARY}
            >
              <Pencil className="size-4" />
              Edit Pengguna
            </button>
            {user?.status === "LOCKED" && (
              <button
                type="button"
                onClick={() => void handleUnlock()}
                disabled={busy}
                className={BTN_SECONDARY}
              >
                <Unlock className="size-4" />
                Buka Akun (Unlock)
              </button>
            )}
            <button
              type="button"
              onClick={() => void handleToggleStatus()}
              disabled={busy}
              className={BTN_SECONDARY}
            >
              <UserCog className="size-4" />
              {user?.status === "ACTIVE" ? "Tangguhkan (Suspend)" : "Aktifkan Akun"}
            </button>
            {!user?.is_admin && (
              <button
                type="button"
                onClick={() => void handleTriggerResetPassword()}
                disabled={busy}
                className={BTN_SECONDARY}
              >
                <KeyRound className="size-4" />
                Reset Kata Sandi
              </button>
            )}
          </div>
        }
      />

      {actionSuccess && (
        <div
          role="alert"
          className="mb-4 rounded-lg bg-[var(--status-approved-tint)] px-3 py-2 text-xs text-[var(--status-approved-text)] border border-[var(--status-approved-edge)]"
        >
          {actionSuccess}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-lg bg-[var(--status-rejected-tint)] px-3 py-2 text-xs text-[var(--status-rejected-text)] border border-[var(--status-rejected-edge)]"
        >
          {error}
        </div>
      )}

      {/* Edit User Modal Dialog */}
      {isEditing && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-xs"
        >
          <div className="relative w-full max-w-lg rounded-xl bg-panel p-6 border border-line focus:outline-none max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-line">
              <h3 className="text-sm font-semibold text-ink-12">Edit Pengguna: {user?.username}</h3>
              <button
                type="button"
                onClick={() => setIsEditing(false)}
                className="text-ink-10 hover:text-ink-12"
              >
                <X className="size-4" />
              </button>
            </div>

            <form onSubmit={handleSaveEdit} className="mt-4 flex flex-col gap-4">
              <div>
                <label className={LABEL}>Nama Lengkap</label>
                <input
                  value={editFullName}
                  onChange={(e) => setEditFullName(e.target.value)}
                  required
                  className={FIELD}
                />
              </div>

              <div>
                <label className={LABEL}>Email</label>
                <input
                  type="email"
                  value={editEmail}
                  onChange={(e) => setEditEmail(e.target.value)}
                  className={FIELD}
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className={LABEL}>Status Akun</label>
                  <select
                    value={editStatus}
                    onChange={(e) => setEditStatus(e.target.value)}
                    className={FIELD}
                  >
                    <option value="ACTIVE">ACTIVE</option>
                    <option value="SUSPENDED">SUSPENDED</option>
                    <option value="INVITED">INVITED</option>
                    <option value="LOCKED">LOCKED</option>
                  </select>
                </div>
                <div className="flex items-end pb-1.5">
                  <label className="flex items-center gap-2 cursor-pointer text-xs text-ink-11">
                    <input
                      type="checkbox"
                      checked={editIsAdmin}
                      onChange={(e) => setEditIsAdmin(e.target.checked)}
                      className="size-4 rounded border-ink-4 text-primary focus:ring-primary"
                    />
                    Superadmin Platform
                  </label>
                </div>
              </div>

              {/* Division Assignments */}
              <div className="border-t border-line pt-3">
                <div className="flex items-center justify-between mb-2">
                  <label className="text-xs font-semibold text-ink-12">Penugasan Divisi & Peran</label>
                  <button
                    type="button"
                    onClick={addDivisionToEdit}
                    className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
                  >
                    <Plus className="size-3.5" />
                    Tambah Divisi
                  </button>
                </div>

                {editDivisions.length === 0 ? (
                  <p className="text-xs text-ink-10 italic">Belum ada divisi yang di-assign.</p>
                ) : (
                  <div className="flex flex-col gap-2">
                    {editDivisions.map((item, index) => (
                      <div key={index} className="flex items-center gap-2">
                        <select
                          value={item.division_id}
                          onChange={(e) => updateDivisionInEdit(index, "division_id", e.target.value)}
                          className={`${FIELD} flex-1`}
                        >
                          {allDivisions.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.label} ({d.code})
                            </option>
                          ))}
                        </select>
                        <select
                          value={item.role}
                          onChange={(e) => updateDivisionInEdit(index, "role", e.target.value)}
                          className={`${FIELD} w-44`}
                        >
                          {ROLE_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          onClick={() => removeDivisionFromEdit(index)}
                          className="p-1.5 text-ink-10 hover:text-[var(--status-rejected-text)]"
                          title="Hapus penugasan divisi"
                        >
                          <Trash2 className="size-4" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="mt-4 flex items-center justify-end gap-2 border-t border-line pt-3">
                <button
                  type="button"
                  onClick={() => setIsEditing(false)}
                  className={BTN_GHOST}
                >
                  Batal
                </button>
                <button type="submit" disabled={busy} className={BTN_PRIMARY}>
                  {busy ? <Loader2 className="size-4 animate-spin" /> : "Simpan Perubahan"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Reset Password Modal */}
      {resetModalData && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-xs"
        >
          <div className="relative w-full max-w-md rounded-2xl bg-panel p-6 border border-line">
            <div className="flex items-center justify-between pb-3 border-b border-line">
              <h3 className="text-sm font-semibold text-ink-12">Tautan Reset Kata Sandi Dibuat</h3>
              <button
                type="button"
                onClick={() => setResetModalData(null)}
                className="text-ink-10 hover:text-ink-12"
              >
                <X className="size-4" />
              </button>
            </div>
            <p className="mt-3 text-xs text-ink-10 leading-relaxed">
              Seluruh sesi aktif untuk <strong className="text-ink-12">{user?.full_name}</strong> telah dicabut.
              Tautan berikut berlaku selama <strong>30 menit</strong>. Salin dan kirimkan tautan ini kepada pengguna untuk
              mengatur kata sandi baru secara mandiri:
            </p>
            <div className="mt-3 flex items-center gap-2">
              <input
                type="text"
                readOnly
                value={`${window.location.origin}${resetModalData.reset_url}`}
                className="h-9 flex-1 select-all rounded-lg bg-ink-3 px-2.5 font-mono text-xs text-ink-12 outline-none border border-line"
              />
              <button
                type="button"
                onClick={handleCopyResetLink}
                className={BTN_PRIMARY}
              >
                {resetCopied ? <Check className="size-3.5 text-emerald-400" /> : <Copy className="size-3.5" />}
                {resetCopied ? "Tersalin" : "Salin"}
              </button>
            </div>
            <div className="mt-5 flex justify-end">
              <button
                type="button"
                onClick={() => setResetModalData(null)}
                className={BTN_GHOST}
              >
                Tutup
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        {/* User Identity Info */}
        <section className="rounded-xl bg-panel p-4 border border-line">
          <h2 className="text-sm font-semibold text-ink-12">Informasi Akun</h2>
          <dl className="mt-3 divide-y divide-line text-xs">
            <div className="flex justify-between py-2">
              <dt className="text-ink-10">Nama Lengkap</dt>
              <dd className="font-medium text-ink-12">{user?.full_name || "–"}</dd>
            </div>
            <div className="flex justify-between py-2">
              <dt className="text-ink-10">Username</dt>
              <dd className="font-mono text-ink-12">{user?.username || "–"}</dd>
            </div>
            <div className="flex justify-between py-2">
              <dt className="text-ink-10">Email</dt>
              <dd className="text-ink-12">{user?.email || "–"}</dd>
            </div>
            <div className="flex justify-between py-2">
              <dt className="text-ink-10">Status Akun</dt>
              <dd>
                {user?.status ? <StatusBadge status={user.status} /> : "–"}
              </dd>
            </div>
            <div className="flex justify-between py-2">
              <dt className="text-ink-10">Tipe Pengguna</dt>
              <dd className="font-medium text-ink-12">
                {user?.is_admin ? "Platform Superadmin" : "Divisional User"}
              </dd>
            </div>
          </dl>
        </section>

        {/* Roles & Divisions Assigned */}
        <section className="rounded-xl bg-panel p-4 border border-line lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink-12">Penugasan Divisi & Peran</h2>
            <button
              type="button"
              onClick={openEditModal}
              className="text-xs text-primary hover:underline inline-flex items-center gap-1"
            >
              <Pencil className="size-3" />
              Kelola Penugasan
            </button>
          </div>
          <p className="mt-0.5 text-xs text-ink-10">
            Daftar divisi tempat pengguna ini beroperasi beserta hak aksesnya (Maker/Checker/Admin).
          </p>
          <div className="mt-3">
            <PlatformTable
              flush
              columns={ROLE_COLUMNS}
              rowKey={(row) => row.id}
              state={
                loading
                  ? { kind: "loading" }
                  : {
                      kind: "ready",
                      rows: user?.divisions || [],
                    }
              }
            />
          </div>
        </section>
      </div>
    </div>
  );
}
