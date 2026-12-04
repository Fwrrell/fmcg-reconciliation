import { useCallback, useEffect, useMemo, useState } from "react";
import { Check, Copy, KeyRound, Pencil, RefreshCw, UserPlus } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { Skeleton } from "@/components/easyui/skeleton";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Button } from "@/components/ui/button";
import { CreateUserModal } from "@/components/users/CreateUserModal";
import { EditUserModal } from "@/components/users/EditUserModal";
import { ROLE_LABEL } from "@/lib/permissions";
import { listUsers, resetUserPassword, type PlatformUser, type ResetPasswordResponse } from "@/services/admin";
import { useAuthStore } from "@/store/useAuthStore";

export default function TeamPage() {
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivision = divisions.find((d) => d.id === activeDivisionId);

  const [members, setMembers] = useState<PlatformUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [editingMember, setEditingMember] = useState<PlatformUser | null>(null);

  // Reset password modal state
  const [resetData, setResetData] = useState<{ user: PlatformUser; result: ResetPasswordResponse } | null>(null);
  const [resetCopied, setResetCopied] = useState(false);
  const [resetBusy, setResetBusy] = useState(false);

  const handleTriggerReset = async (targetUser: PlatformUser) => {
    if (!window.confirm(`Yakin ingin membuat tautan reset password untuk ${targetUser.full_name}? Seluruh sesi aktif pengguna ini akan langsung dicabut.`)) {
      return;
    }
    setResetBusy(true);
    try {
      const res = await resetUserPassword(targetUser.id);
      setResetData({ user: targetUser, result: res });
      await loadTeam();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Gagal membuat tautan reset password.");
    } finally {
      setResetBusy(false);
    }
  };

  const handleCopyReset = async () => {
    if (!resetData) return;
    const fullUrl = `${window.location.origin}${resetData.result.reset_url}`;
    await navigator.clipboard.writeText(fullUrl);
    setResetCopied(true);
    setTimeout(() => setResetCopied(false), 2500);
  };

  const loadTeam = useCallback(async () => {
    if (!activeDivisionId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await listUsers({ division_id: activeDivisionId });
      setMembers(res.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat daftar anggota divisi.");
    } finally {
      setLoading(false);
    }
  }, [activeDivisionId]);

  useEffect(() => {
    void loadTeam();
  }, [loadTeam]);

  const columns = useMemo<DataTableColumn<PlatformUser>[]>(
    () => [
      {
        key: "full_name",
        header: "Nama",
        accessor: (r) => r.full_name,
        primary: true,
        cell: (r) => (
          <span className="font-semibold text-neutral-900 dark:text-neutral-100">
            {r.full_name}
          </span>
        ),
        width: "1.5fr",
      },
      {
        key: "username",
        header: "Username / Email",
        accessor: (r) => r.username,
        cell: (r) => (
          <div>
            <span className="font-mono text-xs text-neutral-800 dark:text-neutral-200">{r.username}</span>
            {r.email && <span className="block text-xs text-neutral-400">{r.email}</span>}
          </div>
        ),
        width: "1.5fr",
      },
      {
        key: "role",
        header: "Peran di Divisi",
        accessor: (r) => {
          const divAssignment = r.divisions.find((d) => d.id === activeDivisionId);
          return r.is_admin ? "Superadmin" : divAssignment ? ROLE_LABEL[divAssignment.role] ?? divAssignment.role : "–";
        },
        cell: (r) => {
          const divAssignment = r.divisions.find((d) => d.id === activeDivisionId);
          const roleLabel = r.is_admin ? "Superadmin" : divAssignment ? ROLE_LABEL[divAssignment.role] ?? divAssignment.role : "–";
          return (
            <span className="inline-flex rounded-md bg-neutral-100 px-2 py-0.5 text-xs font-medium text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
              {roleLabel}
            </span>
          );
        },
        width: "140px",
      },
      {
        key: "status",
        header: "Status Akun",
        accessor: (r) => r.status,
        cell: (r) => <StatusBadge status={r.status} />,
        width: "120px",
      },
      {
        key: "actions",
        header: "Aksi",
        align: "right",
        sortable: false,
        cell: (r) => (
          <div className="flex items-center justify-end gap-1.5">
            <Button
              variant="outline"
              size="sm"
              onClick={(e) => {
                e.stopPropagation();
                setEditingMember(r);
              }}
              leftIcon={<Pencil className="size-3 text-neutral-500" />}
            >
              Edit
            </Button>
            {r.is_admin ? (
              <span
                className="text-[11px] font-medium text-neutral-400 px-2 py-1"
                title="Akun Superadmin tidak dapat direset oleh admin divisi."
              >
                Superadmin
              </span>
            ) : (
              <Button
                variant="ghost"
                size="sm"
                title="Reset Password"
                disabled={resetBusy}
                onClick={(e) => {
                  e.stopPropagation();
                  void handleTriggerReset(r);
                }}
                leftIcon={<KeyRound className="size-3 text-neutral-500" />}
              >
                Reset Sandi
              </Button>
            )}
          </div>
        ),
        width: "160px",
      },
    ],
    [resetBusy]
  );

  return (
    <div>
      <PageHeader
        title={`Tim & Akses Divisi ${activeDivision?.label || ""}`}
        description="Daftar rekan kerja dan staf yang ditugaskan di divisi ini beserta hak akses operasionalnya."
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadTeam()}
              leftIcon={<RefreshCw className="size-4" />}
            >
              Muat Ulang
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={() => setIsCreateModalOpen(true)}
              leftIcon={<UserPlus className="size-4" />}
            >
              Tambah Anggota
            </Button>
          </div>
        }
      />

      {error ? (
        <div
          role="alert"
          className="rounded-xl bg-red-50 p-4 text-xs text-red-700 border border-red-200 dark:bg-red-950/30 dark:border-red-900/50 dark:text-red-300"
        >
          {error}
        </div>
      ) : loading ? (
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-6 dark:border-neutral-800/70 dark:bg-neutral-900">
          <Skeleton className="h-10 w-full mb-4" />
          <Skeleton className="h-12 w-full mb-2" />
          <Skeleton className="h-12 w-full mb-2" />
          <Skeleton className="h-12 w-full" />
        </div>
      ) : members.length === 0 ? (
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-12 text-center dark:border-neutral-800/70 dark:bg-neutral-900">
          <EmptyState
            title="Belum ada anggota tim"
            description={`Belum ada anggota tim yang ditugaskan di divisi ${activeDivision?.label || "ini"}.`}
          />
        </div>
      ) : (
        <div className="rounded-2xl border border-neutral-200/70 bg-white overflow-hidden dark:border-neutral-800/70 dark:bg-neutral-900">
          <DataTable
            rows={members}
            columns={columns}
            selectable={false}
            searchable={false}
            pageSize={Infinity}
          />
        </div>
      )}

      {/* Reset Password Modal */}
      {resetData && (
        <SettleModal
          open={Boolean(resetData)}
          onClose={() => setResetData(null)}
          size="sm"
          title="Tautan Reset Kata Sandi Dibuat"
          description={`Seluruh sesi aktif untuk ${resetData.user.full_name} telah dicabut. Tautan ini berlaku selama 30 menit.`}
          footer={
            <Button variant="ghost" size="sm" onClick={() => setResetData(null)}>
              Tutup
            </Button>
          }
        >
          <div className="space-y-3 pt-1">
            <p className="text-xs text-neutral-600 dark:text-neutral-400 leading-relaxed">
              Salin dan kirimkan tautan ini kepada anggota untuk mengatur kata sandi baru secara mandiri:
            </p>
            <div className="flex items-center gap-2">
              <input
                type="text"
                readOnly
                value={`${window.location.origin}${resetData.result.reset_url}`}
                className="h-9 flex-1 select-all rounded-lg border border-neutral-300 bg-neutral-50 px-2.5 font-mono text-xs text-neutral-800 outline-none dark:border-neutral-700 dark:bg-neutral-950 dark:text-neutral-200"
              />
              <Button
                type="button"
                variant="primary"
                size="sm"
                onClick={handleCopyReset}
                leftIcon={resetCopied ? <Check className="size-3.5 text-emerald-400" /> : <Copy className="size-3.5" />}
              >
                {resetCopied ? "Tersalin" : "Salin"}
              </Button>
            </div>
          </div>
        </SettleModal>
      )}

      {/* Create User Modal */}
      <CreateUserModal
        open={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        onSuccess={() => void loadTeam()}
        defaultDivisionId={activeDivisionId ?? undefined}
      />

      {/* Edit User Modal */}
      <EditUserModal
        open={Boolean(editingMember)}
        user={editingMember}
        onClose={() => setEditingMember(null)}
        onSuccess={() => void loadTeam()}
      />
    </div>
  );
}
