import { useEffect, useState } from "react";
import { Check, CheckCircle2, Copy, ExternalLink, Loader2, UserPlus } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import { createUser, listAllDivisions, type DivisionItem } from "@/services/admin";
import { useAuthStore } from "@/store/useAuthStore";
import { ROLE_OPTIONS } from "@/lib/permissions";
import { Button } from "@/components/ui/button";
import { DivisionRolePicker, type DivisionAssignment } from "./DivisionRolePicker";

export interface CreateUserModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess?: () => void;
  defaultDivisionId?: string;
}

export function CreateUserModal({
  open,
  onClose,
  onSuccess,
  defaultDivisionId,
}: CreateUserModalProps) {
  const authDivisions = useAuthStore((state) => state.divisions);

  const [divisions, setDivisions] = useState<DivisionItem[]>([]);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [usernameManual, setUsernameManual] = useState(false);
  const [role, setRole] = useState<"STAFF" | "ADMIN" | "SUPERADMIN">("STAFF");
  const [assignments, setAssignments] = useState<DivisionAssignment[]>([]);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Success invitation state
  const [inviteUrl, setInviteUrl] = useState<string | null>(null);
  const [createdName, setCreatedName] = useState("");
  const [copied, setCopied] = useState(false);

  // Fetch divisions when opened
  useEffect(() => {
    if (!open) return;
    let active = true;
    void listAllDivisions()
      .then((res) => {
        if (active && res && res.length > 0) {
          setDivisions(res);
          if (assignments.length === 0) {
            const initialId = defaultDivisionId || res[0].id;
            setAssignments([{ division_id: initialId, role: "STAFF" }]);
          }
        }
      })
      .catch(() => {
        if (active && authDivisions.length > 0) {
          const mapped = authDivisions.map((d) => ({
            ...d,
            principal: d.code,
            sort_order: 1,
            is_active: true,
          }));
          setDivisions(mapped);
          if (assignments.length === 0) {
            const initialId = defaultDivisionId || authDivisions[0].id;
            setAssignments([{ division_id: initialId, role: "STAFF" }]);
          }
        }
      });

    return () => {
      active = false;
    };
  }, [open, defaultDivisionId, authDivisions, assignments.length]);

  const handleEmailChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = e.target.value;
    setEmail(val);
    if (!usernameManual) {
      const generated = val.split("@")[0].toLowerCase().replace(/[^a-z0-9._]/g, "");
      setUsername(generated);
    }
  };

  const handleUsernameChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = e.target.value.toLowerCase().replace(/[^a-z0-9._]/g, "");
    setUsername(val);
    setUsernameManual(true);
    if (!val) {
      setUsernameManual(false);
    }
  };

  const resetForm = () => {
    setFullName("");
    setEmail("");
    setUsername("");
    setUsernameManual(false);
    setRole("STAFF");
    setAssignments(defaultDivisionId ? [{ division_id: defaultDivisionId, role: "STAFF" }] : []);
    setError(null);
    setInviteUrl(null);
    setCreatedName("");
    setCopied(false);
  };

  const handleClose = () => {
    if (inviteUrl) {
      onSuccess?.();
    }
    resetForm();
    onClose();
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!fullName.trim()) {
      setError("Nama lengkap wajib diisi.");
      return;
    }
    if (!email.trim()) {
      setError("Email wajib diisi.");
      return;
    }
    if (!username.trim()) {
      setError("Username login wajib diisi.");
      return;
    }
    if (role !== "SUPERADMIN" && assignments.length === 0) {
      setError("Pilih minimal satu divisi penempatan.");
      return;
    }

    setSubmitting(true);
    setError(null);

    try {
      const isSuper = role === "SUPERADMIN";
      const res = await createUser({
        full_name: fullName.trim(),
        email: email.trim(),
        username: username.trim(),
        role,
        division_id: isSuper ? undefined : assignments[0]?.division_id,
        divisions: isSuper
          ? undefined
          : assignments.map((a) => ({ division_id: a.division_id, role: a.role })),
        is_admin: isSuper,
      });

      if (res.invite_url) {
        const fullUrl = `${window.location.origin}${res.invite_url}`;
        setInviteUrl(fullUrl);
        setCreatedName(fullName.trim());
      } else {
        onSuccess?.();
        handleClose();
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Gagal membuat pengguna.";
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const handleCopyLink = async () => {
    if (!inviteUrl) return;
    try {
      await navigator.clipboard.writeText(inviteUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      // fallback
    }
  };

  return (
    <SettleModal
      open={open}
      onClose={handleClose}
      size="md"
      title={inviteUrl ? "Undangan Berhasil Dibuat" : "Tambah Pengguna Baru"}
      description={
        inviteUrl
          ? "Akun pengguna telah dibuat dengan status INVITED. Salin tautan aktivasi mandiri di bawah."
          : "Lengkapi data pengguna. Kata sandi akan dibuat mandiri oleh pengguna melalui tautan undangan 72 jam."
      }
      footer={
        inviteUrl ? (
          <div className="flex w-full items-center justify-between">
            <a
              href={inviteUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-xs text-neutral-500 hover:text-neutral-800 dark:hover:text-neutral-200"
            >
              <ExternalLink className="size-3" />
              Buka Aktivasi
            </a>
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={() => {
                onSuccess?.();
                resetForm();
                onClose();
              }}
            >
              Selesai
            </Button>
          </div>
        ) : (
          <div className="flex w-full items-center justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={submitting}
              onClick={handleClose}
            >
              Batal
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={submitting}
              onClick={() => void handleSubmit()}
              leftIcon={
                submitting ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : (
                  <UserPlus className="size-3.5" />
                )
              }
            >
              {submitting ? "Menyimpan..." : "Buat Pengguna"}
            </Button>
          </div>
        )
      }
    >
      {inviteUrl ? (
        <div className="space-y-4 pt-1">
          <div className="flex items-center gap-3 text-emerald-600 dark:text-emerald-400">
            <CheckCircle2 className="size-6 shrink-0" />
            <span className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
              Pengguna Berhasil Ditambahkan
            </span>
          </div>

          <p className="text-xs text-neutral-600 dark:text-neutral-400 leading-relaxed">
            Akun untuk <strong className="text-neutral-900 dark:text-neutral-100">{createdName}</strong> telah berhasil dibuat.
            Sesuai kebijakan keamanan, admin tidak menentukan kata sandi. Kirimkan tautan di bawah kepada pengguna untuk
            membuat kata sandi minimal 12 karakter. Tautan ini berlaku selama <strong>72 jam</strong>.
          </p>

          <div className="rounded-xl border border-neutral-200 bg-neutral-50 p-3 dark:border-neutral-800 dark:bg-neutral-950">
            <label className="block text-[11px] font-semibold text-neutral-500 uppercase tracking-wider">
              Tautan Undangan & Aktivasi
            </label>
            <div className="mt-1.5 flex items-center gap-2">
              <input
                type="text"
                readOnly
                value={inviteUrl}
                className="h-9 flex-1 select-all rounded-lg border border-neutral-300 bg-white px-2.5 font-mono text-xs text-neutral-800 outline-none dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-200"
              />
              <Button
                type="button"
                variant="primary"
                size="sm"
                onClick={handleCopyLink}
                leftIcon={copied ? <Check className="size-3.5 text-emerald-400" /> : <Copy className="size-3.5" />}
              >
                {copied ? "Tersalin" : "Salin"}
              </Button>
            </div>
          </div>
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

          {/* 1. Nama Lengkap */}
          <div>
            <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
              Nama Lengkap <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="contoh: Rahmat Hidayat"
              className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-900 outline-none transition-colors placeholder:text-neutral-400 focus:border-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
            />
          </div>

          {/* 2. Email */}
          <div>
            <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
              Email <span className="text-red-500">*</span>
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={handleEmailChange}
              placeholder="rahmat@perusahaan.co.id"
              className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-900 outline-none transition-colors placeholder:text-neutral-400 focus:border-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
            />
          </div>

          {/* 3. Username Login (Auto Generated) */}
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300">
                Username Login <span className="text-red-500">*</span>
              </label>
              {!usernameManual && username && (
                <span className="text-[11px] text-neutral-400">Otomatis dari email</span>
              )}
            </div>
            <input
              type="text"
              required
              value={username}
              onChange={handleUsernameChange}
              placeholder="rahmat.hidayat"
              className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 font-mono text-xs text-neutral-900 outline-none transition-colors placeholder:text-neutral-400 focus:border-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
            />
            <p className="mt-1 text-[11px] text-neutral-400 leading-normal">
              Digunakan saat login. Diisi otomatis dari awalan email namun tetap dapat diubah.
            </p>
          </div>

          {/* 4. Peran (Role Default) */}
          <div>
            <label className="block text-xs font-semibold text-neutral-700 dark:text-neutral-300 mb-1.5">
              Peran Utama <span className="text-red-500">*</span>
            </label>
            <select
              value={role}
              onChange={(e) => {
                const nextRole = e.target.value as "STAFF" | "ADMIN" | "SUPERADMIN";
                setRole(nextRole);
                if (nextRole !== "SUPERADMIN") {
                  setAssignments((prev) =>
                    prev.map((a) => ({ ...a, role: nextRole }))
                  );
                }
              }}
              className="h-9 w-full rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-900 outline-none transition-colors focus:border-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
            >
              {ROLE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <p className="mt-1 text-[11px] text-neutral-400 leading-normal">
              {role === "STAFF" && "Staff: dapat membuat entri promo dan melihat laporan divisi."}
              {role === "ADMIN" && "Admin: dapat menyetujui klaim, mengelola anggota tim, dan konfigurasi divisi."}
              {role === "SUPERADMIN" && "Superadmin: pemilik/pengembang platform dengan akses penuh lintas divisi."}
            </p>
          </div>

          {/* 5. Divisi Penempatan (Searchable Component) */}
          {role === "SUPERADMIN" ? (
            <div className="rounded-lg border border-neutral-200 bg-neutral-50 p-3 text-xs text-neutral-600 dark:border-neutral-800 dark:bg-neutral-900/50 dark:text-neutral-400">
              <span className="font-semibold text-neutral-900 dark:text-neutral-100">Akses Global:</span> Pengguna Superadmin otomatis memiliki akses ke semua divisi operasional.
            </div>
          ) : (
            <div className="border-t border-neutral-100 pt-3 dark:border-neutral-800/80">
              <DivisionRolePicker
                divisions={divisions}
                assignments={assignments}
                onChange={setAssignments}
                defaultRole={role}
              />
            </div>
          )}
        </form>
      )}
    </SettleModal>
  );
}
