import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { LogOut, ShieldAlert } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { Form, FormItem, FormLabel, FormControl, FormMessage, Input } from "@/components/ui/form";
import { changePassword, logoutAll } from "@/services/api";
import { useAuthStore } from "@/store/useAuthStore";
import { ROLE_LABEL } from "@/lib/permissions";

type Values = { current: string; next: string; confirm: string };
type FieldName = keyof Values;

function validate(values: Values): Partial<Record<FieldName, string>> {
  const errors: Partial<Record<FieldName, string>> = {};
  if (!values.current) errors.current = "Password saat ini wajib diisi.";
  if (!values.next) errors.next = "Password baru wajib diisi.";
  else if (values.next.length < 12) errors.next = "Password baru minimal 12 karakter.";
  if (!values.confirm) errors.confirm = "Ulangi password baru.";
  else if (values.next && values.confirm !== values.next) errors.confirm = "Kedua password baru tidak sama.";
  return errors;
}

export default function ProfilPage() {
  const navigate = useNavigate();
  const user = useAuthStore((state) => state.user);
  const divisions = useAuthStore((state) => state.divisions);

  const [values, setValues] = useState<Values>({ current: "", next: "", confirm: "" });
  const [touched, setTouched] = useState<Partial<Record<FieldName, boolean>>>({});
  const [submitting, setSubmitting] = useState(false);
  const [loggingOutAll, setLoggingOutAll] = useState(false);
  const [success, setSuccess] = useState<string | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);

  const errors = validate(values);
  const visibleError = (field: FieldName) => (touched[field] ? errors[field] : undefined);

  const set = (field: FieldName, value: string) => setValues((prev) => ({ ...prev, [field]: value }));
  const touch = (field: FieldName) => () => setTouched((prev) => ({ ...prev, [field]: true }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setTouched({ current: true, next: true, confirm: true });
    if (Object.keys(errors).length > 0) return;

    setSubmitting(true);
    setServerError(null);
    setSuccess(null);
    try {
      await changePassword(values.current, values.next);
      setSuccess("Password berhasil diubah.");
      setValues({ current: "", next: "", confirm: "" });
      setTouched({});
    } catch (err: unknown) {
      setServerError(err instanceof Error ? err.message : "Gagal mengganti password.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogoutAll = async () => {
    if (!window.confirm("Yakin ingin keluar dari semua perangkat? Seluruh sesi login Anda akan dicabut dan Anda harus login kembali.")) {
      return;
    }
    setLoggingOutAll(true);
    try {
      await logoutAll();
      navigate("/login", { replace: true });
    } catch {
      navigate("/login", { replace: true });
    } finally {
      setLoggingOutAll(false);
    }
  };

  return (
    <div>
      <PageHeader title="Profil & Keamanan" description="Data akun Anda dan pengaturan keamanan kata sandi." />

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="rounded-2xl border border-neutral-200/70 bg-white p-6 dark:border-neutral-800/70 dark:bg-neutral-900">
          <h2 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">Data Akun</h2>
          <dl className="mt-3 grid gap-x-6 gap-y-3 sm:grid-cols-2">
            {[
              ["Nama lengkap", user?.full_name ?? "–"],
              ["Username", user?.username ?? "–"],
              ["Status akun", user?.status ?? "–"],
              ["Tipe akun", user?.is_admin ? "Superadministrator" : "Staff operasional"],
            ].map(([label, value]) => (
              <div key={label} className="flex items-baseline justify-between gap-3 border-b border-neutral-100 dark:border-neutral-800 py-2">
                <dt className="text-xs text-neutral-500">{label}</dt>
                <dd className="text-sm font-medium text-neutral-900 dark:text-neutral-100">{value}</dd>
              </div>
            ))}
          </dl>

          <h2 className="mt-6 text-sm font-semibold text-neutral-900 dark:text-neutral-100">Penugasan Divisi & Peran</h2>
          {divisions.length === 0 ? (
            <p className="mt-2 text-sm text-neutral-500">Akun ini belum terdaftar di divisi mana pun.</p>
          ) : (
            <ul className="mt-3 overflow-hidden rounded-xl border border-neutral-200/70 divide-y divide-neutral-100 dark:border-neutral-800 dark:divide-neutral-800">
              {divisions.map((division) => (
                <li
                  key={division.id}
                  className="flex items-center justify-between gap-3 px-4 py-2.5 bg-neutral-50/50 dark:bg-neutral-800/40"
                >
                  <span className="text-sm font-medium text-neutral-900 dark:text-neutral-100">
                    {division.label} <span className="text-xs text-neutral-400 font-mono">({division.code})</span>
                  </span>
                  <span className="inline-flex rounded-md bg-neutral-200/70 dark:bg-neutral-700 px-2 py-0.5 text-xs text-neutral-700 dark:text-neutral-300">
                    {ROLE_LABEL[division.role] ?? division.role}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="flex flex-col gap-4">
          <div className="rounded-2xl border border-neutral-200/70 bg-white p-6 dark:border-neutral-800/70 dark:bg-neutral-900">
            <h2 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">Ganti Password</h2>
            <p className="mt-0.5 text-xs text-neutral-500">Perbarui kata sandi akun Anda secara mandiri.</p>

            {success && (
              <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-700 dark:border-emerald-900/50 dark:bg-emerald-950/30 dark:text-emerald-300">
                {success}
              </div>
            )}

            {serverError && (
              <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300">
                {serverError}
              </div>
            )}

            <Form className="mt-4 space-y-3" onSubmit={handleSubmit}>
              <FormItem>
                <FormLabel required>Password Saat Ini</FormLabel>
                <FormControl>
                  <Input
                    type="password"
                    showPasswordToggle
                    autoComplete="current-password"
                    value={values.current}
                    onChange={(e) => set("current", e.target.value)}
                    onBlur={touch("current")}
                    error={Boolean(visibleError("current"))}
                  />
                </FormControl>
                <FormMessage error={visibleError("current")} />
              </FormItem>

              <FormItem>
                <FormLabel required>Password Baru</FormLabel>
                <FormControl>
                  <Input
                    type="password"
                    showPasswordToggle
                    autoComplete="new-password"
                    value={values.next}
                    onChange={(e) => set("next", e.target.value)}
                    onBlur={touch("next")}
                    error={Boolean(visibleError("next"))}
                  />
                </FormControl>
                <FormMessage error={visibleError("next")} />
              </FormItem>

              <FormItem>
                <FormLabel required>Ulangi Password Baru</FormLabel>
                <FormControl>
                  <Input
                    type="password"
                    showPasswordToggle
                    autoComplete="new-password"
                    value={values.confirm}
                    onChange={(e) => set("confirm", e.target.value)}
                    onBlur={touch("confirm")}
                    error={Boolean(visibleError("confirm"))}
                  />
                </FormControl>
                <FormMessage error={visibleError("confirm")} />
              </FormItem>

              <Button
                type="submit"
                variant="primary"
                fullWidth
                isLoading={submitting}
                loadingText="Menyimpan…"
                className="mt-4"
              >
                Simpan Password Baru
              </Button>
            </Form>
          </div>

          {/* Sesi & Keamanan Perangkat */}
          <div className="rounded-2xl border border-neutral-200/70 bg-white p-6 dark:border-neutral-800/70 dark:bg-neutral-900">
            <h2 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100 flex items-center gap-2">
              <ShieldAlert className="size-4 text-amber-500" />
              Sesi & Keamanan Akun
            </h2>
            <p className="mt-1 text-xs text-neutral-500 leading-relaxed">
              Jika Anda mencurigai adanya aktivitas tidak wajar atau kehilangan perangkat, Anda dapat mencabut seluruh
              sesi aktif akun ini di semua browser dan perangkat.
            </p>
            <Button
              type="button"
              variant="outline"
              fullWidth
              onClick={() => void handleLogoutAll()}
              disabled={loggingOutAll}
              leftIcon={<LogOut className="size-4 text-red-500" />}
              className="mt-4 border-red-200 text-red-600 hover:bg-red-50 dark:border-red-900/50 dark:text-red-400 dark:hover:bg-red-950/30"
            >
              {loggingOutAll ? "Memproses…" : "Keluar dari Semua Perangkat"}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
