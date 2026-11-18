import { useEffect, useState } from "react";
import { Check, CheckCircle2, Copy, ExternalLink, Loader2, UserPlus } from "lucide-react";
import { SettleModal } from "@/components/easyui/settle-modal";
import { createUser, listAllDivisions, type DivisionItem } from "@/services/admin";
import { useAuthStore } from "@/store/useAuthStore";
import { ROLE_OPTIONS } from "@/lib/permissions";
import { Button } from "@/components/ui/button";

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
  const [selectedDivisionIds, setSelectedDivisionIds] = useState<string[]>([]);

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
          if (selectedDivisionIds.length === 0) {
            setSelectedDivisionIds(defaultDivisionId ? [defaultDivisionId] : [res[0].id]);
          }
        }
      })
      .catch(() => {
        if (active && authDivisions.length > 0) {
          const mapped = authDivisions.map((d) => ({ ...d, principal: d.code, sort_order: 1, is_active: true }));
          setDivisions(mapped);
          if (selectedDivisionIds.length === 0) {
            setSelectedDivisionIds(defaultDivisionId ? [defaultDivisionId] : [authDivisions[0].id]);
          }
        }
      });

    return () => {
      active = false;
    };
  }, [open, defaultDivisionId, authDivisions, selectedDivisionIds.length]);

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

  const toggleDivision = (id: string) => {
    setSelectedDivisionIds((prev) =>
      prev.includes(id) ? prev.filter((d) => d !== id) : [...prev, id]
    );
  };

  const selectAllDivisions = () => {
    if (selectedDivisionIds.length === divisions.length) {
      setSelectedDivisionIds([]);
    } else {
      setSelectedDivisionIds(divisions.map((d) => d.id));
    }
  };

  const resetForm = () => {
    setFullName("");
    setEmail("");
    setUsername("");
    setUsernameManual(false);
    setRole("STAFF");
    setSelectedDivisionIds(defaultDivisionId ? [defaultDivisionId] : []);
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

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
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
    if (role !== "SUPERADMIN" && selectedDivisionIds.length === 0) {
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
        division_id: isSuper ? undefined : selectedDivisionIds[0],
        divisions: isSuper
          ? undefined
          : selectedDivisionIds.map((divId) => ({ division_id: divId, role })),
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
      // clipboard fallback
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
    >
      {inviteUrl ? (
        <div className="space-y-4 pt-1">
          <div className="flex items-center gap-3 text-emerald-600 dark:text-emerald-400">
            <CheckCircle2 className="size-6" />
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

          <div className="mt-5 flex items-center justify-between border-t border-neutral-100 dark:border-neutral-800 pt-4">
            <a
              href={inviteUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-xs text-neutral-500 hover:text-neutral-800 dark:hover:text-neutral-200"
            >
              <ExternalLink className="size-3" />
              Buka Halaman Aktivasi
            </a>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  onSuccess?.();
                  resetForm();
                }}
                leftIcon={<UserPlus className="size-3.5" />}
              >
                Tambah Lain
              </Button>
              <Button variant="primary" size="sm" onClick={handleClose}>
                Selesai
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-3.5 pt-1">
          {error && (
            <div
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300"
            >
              {error}
            </div>
          )}

          {/* 1. Nama Lengkap */}
          <div>
            <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
              Nama Lengkap *
            </label>
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="contoh: Rahmat Hidayat"
              required
              autoComplete="name"
              className="h-9 w-full rounded-lg border border-neutral-300 bg-white px-3 text-xs text-neutral-900 outline-none focus:border-primary focus:ring-1 focus:ring-primary dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100"
            />
          </div>

          {/* 2. Email */}
          <div>
            <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
              Email *
            </label>
            <input
              type="email"
              value={email}
              onChange={handleEmailChange}
              placeholder="rahmat@perusahaan.co.id"
              required
              autoComplete="email"
              className="h-9 w-full rounded-lg border border-neutral-300 bg-white px-3 text-xs text-neutral-900 outline-none focus:border-primary focus:ring-1 focus:ring-primary dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100"
            />
          </div>

          {/* 3. Username (Generated dari Email, Tetap Editable) */}
          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300">
                Username Login *
              </label>
              <span className="text-[11px] text-neutral-400">
                {usernameManual ? "Disesuaikan manual" : "Otomatis dari email"}
              </span>
            </div>
            <input
              type="text"
              value={username}
              onChange={handleUsernameChange}
              placeholder="rahmat.hidayat"
              required
              autoComplete="username"
              className="h-9 w-full rounded-lg border border-neutral-300 bg-white px-3 font-mono text-xs text-neutral-900 outline-none focus:border-primary focus:ring-1 focus:ring-primary dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100"
            />
            <p className="mt-1 text-[11px] text-neutral-400">
              Digunakan saat login. Diisi otomatis dari awalan email namun tetap dapat diubah.
            </p>
          </div>

          {/* 4. Peran (Strictly 3 options: Staff, Admin, Superadmin) */}
          <div>
            <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
              Peran (Role) *
            </label>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as "STAFF" | "ADMIN" | "SUPERADMIN")}
              className="h-9 w-full rounded-lg border border-neutral-300 bg-white px-3 text-xs text-neutral-900 outline-none focus:border-primary focus:ring-1 focus:ring-primary dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100"
            >
              {ROLE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <p className="mt-1 text-[11px] text-neutral-400">
              {role === "STAFF" && "Staff: dapat membuat entri promo dan melihat laporan divisi."}
              {role === "ADMIN" && "Admin: persetujuan entri promo (approver) dan kelola tim divisi."}
              {role === "SUPERADMIN" && "Superadmin: akses platform penuh seluruh divisi dan konfigurasi sistem."}
            </p>
          </div>

          {/* 5. Divisi Penempatan (Multi-selection checklist) */}
          {role !== "SUPERADMIN" ? (
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300">
                  Divisi Penempatan * ({selectedDivisionIds.length} dipilih)
                </label>
                <button
                  type="button"
                  onClick={selectAllDivisions}
                  className="text-[11px] font-medium text-primary hover:underline"
                >
                  {selectedDivisionIds.length === divisions.length ? "Batal Pilih Semua" : "Pilih Semua"}
                </button>
              </div>

              <div className="max-h-44 overflow-y-auto rounded-lg border border-neutral-200 bg-neutral-50/50 p-2 space-y-1 dark:border-neutral-800 dark:bg-neutral-950/40">
                {divisions.map((d) => {
                  const isChecked = selectedDivisionIds.includes(d.id);
                  return (
                    <label
                      key={d.id}
                      className={`flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-xs transition-colors cursor-pointer select-none ${
                        isChecked
                          ? "bg-white text-neutral-900 border border-neutral-200/80 shadow-xs dark:bg-neutral-900 dark:text-neutral-100 dark:border-neutral-700"
                          : "text-neutral-600 hover:bg-neutral-100/60 dark:text-neutral-400 dark:hover:bg-neutral-800/40"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={() => toggleDivision(d.id)}
                        className="size-4 rounded border-neutral-300 text-primary focus:ring-primary dark:border-neutral-700"
                      />
                      <span className="font-medium">{d.label}</span>
                      <span className="font-mono text-[11px] text-neutral-400">({d.code})</span>
                    </label>
                  );
                })}
              </div>
              <p className="mt-1 text-[11px] text-neutral-400">
                Pilih satu atau beberapa divisi di mana pengguna ini akan ditugaskan.
              </p>
            </div>
          ) : (
            <div className="rounded-lg border border-neutral-200 bg-neutral-50 p-3 dark:border-neutral-800 dark:bg-neutral-900/50">
              <p className="text-xs font-medium text-neutral-800 dark:text-neutral-200">
                Akses Platform Superadmin
              </p>
              <p className="mt-0.5 text-[11px] text-neutral-500">
                Superadmin secara otomatis memiliki hak akses penuh ke seluruh divisi dan konfigurasi sistem.
              </p>
            </div>
          )}

          <div className="mt-5 flex items-center justify-end gap-2 border-t border-neutral-100 dark:border-neutral-800 pt-4">
            <Button type="button" variant="ghost" onClick={handleClose}>
              Batal
            </Button>
            <Button
              type="submit"
              variant="primary"
              disabled={submitting}
              leftIcon={submitting ? <Loader2 className="size-4 animate-spin" /> : <UserPlus className="size-4" />}
            >
              {submitting ? "Memproses…" : "Buat Pengguna"}
            </Button>
          </div>
        </form>
      )}
    </SettleModal>
  );
}
