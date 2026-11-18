import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Check, Copy, KeyRound, Pencil, RefreshCw, Search, UserPlus, X } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { EmptyState } from "@/components/common/EmptyState";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import { Skeleton } from "@/components/easyui/skeleton";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { CreateUserModal } from "@/components/users/CreateUserModal";
import { ROLE_LABEL } from "@/lib/permissions";
import { listUsers, resetUserPassword, type PlatformUser, type ResetPasswordResponse } from "@/services/admin";

export default function PlatformUsersPage() {
  const navigate = useNavigate();
  const [users, setUsers] = useState<PlatformUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [keyword, setKeyword] = useState("");
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);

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
      await loadData();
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

  useEffect(() => {
    const timer = window.setTimeout(() => setKeyword(search.trim()), 350);
    return () => window.clearTimeout(timer);
  }, [search]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listUsers({
        q: keyword || undefined,
        page: 1,
        size: 50,
      });
      setUsers(res.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat daftar pengguna platform.");
    } finally {
      setLoading(false);
    }
  }, [keyword]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const columns = useMemo<DataTableColumn<PlatformUser>[]>(
    () => [
      {
        key: "full_name",
        header: "Nama",
        accessor: (r) => r.full_name,
        primary: true,
        cell: (r) => (
          <div>
            <Link
              to={`/platform/pengguna/${r.id}`}
              className="font-semibold text-neutral-900 underline-offset-4 hover:underline dark:text-neutral-100"
            >
              {r.full_name}
            </Link>
            {r.email && <span className="block text-xs text-neutral-400">{r.email}</span>}
          </div>
        ),
        width: "1.8fr",
      },
      {
        key: "username",
        header: "Username",
        accessor: (r) => r.username,
        cell: (r) => <span className="font-mono text-xs text-neutral-800 dark:text-neutral-200">{r.username}</span>,
        width: "130px",
      },
      {
        key: "divisions",
        header: "Divisi",
        accessor: (r) => (r.divisions?.length ? r.divisions.map((d) => d.code).join(", ") : ""),
        cell: (r) => (
          <div className="flex flex-wrap gap-1">
            {r.divisions && r.divisions.length > 0 ? (
              r.divisions.map((d) => (
                <span
                  key={d.id}
                  className="inline-flex rounded-md bg-neutral-100 px-2 py-0.5 text-xs font-medium text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300"
                  title={`${d.label} (${ROLE_LABEL[d.role] ?? d.role})`}
                >
                  {d.code} · {ROLE_LABEL[d.role] ?? d.role}
                </span>
              ))
            ) : (
              <span className="text-xs text-neutral-400">{r.is_admin ? "Superadmin (Semua)" : "–"}</span>
            )}
          </div>
        ),
        width: "2fr",
      },
      {
        key: "role",
        header: "Peran Utama",
        accessor: (r) => (r.is_admin ? "Superadmin" : ROLE_LABEL[r.divisions[0]?.role] || "–"),
        cell: (r) => (
          <span className="text-xs font-medium text-neutral-700 dark:text-neutral-300">
            {r.is_admin ? "Superadmin" : ROLE_LABEL[r.divisions[0]?.role] || "–"}
          </span>
        ),
        width: "130px",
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
                navigate(`/platform/pengguna/${r.id}`);
              }}
              leftIcon={<Pencil className="size-3 text-neutral-500" />}
            >
              Edit
            </Button>
            <Button
              variant="ghost"
              size="sm"
              title="Reset Password Pengguna"
              disabled={resetBusy}
              onClick={(e) => {
                e.stopPropagation();
                void handleTriggerReset(r);
              }}
              leftIcon={<KeyRound className="size-3 text-neutral-500" />}
            >
              Reset
            </Button>
          </div>
        ),
        width: "150px",
      },
    ],
    [navigate, resetBusy]
  );

  return (
    <div>
      <PageHeader
        title="Pengguna Platform"
        description="Daftar seluruh akun pengguna platform beserta status, peran, dan penugasan divisi operasional."
        actions={
          <div className="flex items-center gap-2">
            <div className="w-64">
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Cari nama / username…"
                leftIcon={<Search className="size-4 text-neutral-400" />}
              />
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadData()}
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
              Tambah Pengguna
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
      ) : users.length === 0 ? (
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-12 text-center dark:border-neutral-800/70 dark:bg-neutral-900">
          <EmptyState
            title="Tidak ada pengguna yang cocok"
            description={
              keyword
                ? `Tidak ditemukan akun dengan kata kunci "${keyword}". Coba kata kunci lain.`
                : "Belum ada akun pengguna terdaftar di platform."
            }
          />
        </div>
      ) : (
        <div className="rounded-2xl border border-neutral-200/70 bg-white overflow-hidden dark:border-neutral-800/70 dark:bg-neutral-900">
          <DataTable
            rows={users}
            columns={columns}
            selectable={false}
            searchable={false}
            pageSize={Infinity}
          />
        </div>
      )}

      {/* Reset Password Modal */}
      {resetData && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-xs"
        >
          <div className="relative w-full max-w-md rounded-2xl bg-white p-6 border border-neutral-200 dark:border-neutral-800 dark:bg-neutral-900">
            <div className="flex items-center justify-between pb-3 border-b border-neutral-100 dark:border-neutral-800">
              <h3 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
                Tautan Reset Kata Sandi Dibuat
              </h3>
              <button
                type="button"
                onClick={() => setResetData(null)}
                className="text-neutral-400 hover:text-neutral-700 dark:hover:text-neutral-200"
              >
                <X className="size-4" />
              </button>
            </div>
            <p className="mt-3 text-xs text-neutral-600 dark:text-neutral-400 leading-relaxed">
              Seluruh sesi aktif untuk <strong className="text-neutral-900 dark:text-neutral-100">{resetData.user.full_name}</strong> telah dicabut.
              Tautan berikut berlaku selama <strong>30 menit</strong>. Salin dan kirimkan tautan ini kepada pengguna untuk
              mengatur kata sandi baru secara mandiri:
            </p>
            <div className="mt-3 flex items-center gap-2">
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
            <div className="mt-5 flex justify-end">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setResetData(null)}
              >
                Tutup
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Create User Modal */}
      <CreateUserModal
        open={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        onSuccess={() => void loadData()}
      />
    </div>
  );
}
