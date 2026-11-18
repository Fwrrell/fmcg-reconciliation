import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { AlertCircle, Boxes, CheckCircle2, Eye, EyeOff, Loader2, Lock, ShieldCheck } from "lucide-react";
import { acceptInvite, getInviteInfo, persistActiveDivision, type InviteInfoResponse } from "@/services/api";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";
import { Button } from "@/components/ui/button";

export default function AktivasiPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token") || "";
  const navigate = useNavigate();
  const setAuth = useAuthStore((state) => state.setAuth);

  const [loadingToken, setLoadingToken] = useState(true);
  const [tokenError, setTokenError] = useState<string | null>(null);
  const [inviteInfo, setInviteInfo] = useState<InviteInfoResponse | null>(null);

  // Form state
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  useEffect(() => {
    if (!token) {
      setLoadingToken(false);
      setTokenError("Token aktivasi tidak ditemukan. Pastikan tautan yang Anda buka lengkap.");
      return;
    }

    let isMounted = true;
    setLoadingToken(true);
    setTokenError(null);

    void getInviteInfo(token)
      .then((data) => {
        if (!isMounted) return;
        setInviteInfo(data);
      })
      .catch((err) => {
        if (!isMounted) return;
        const msg = getApiErrorMessage(
          err,
          "Tautan aktivasi tidak valid atau telah kadaluarsa. Tautan undangan berlaku 72 jam dan tautan reset berlaku 30 menit."
        );
        setTokenError(msg);
      })
      .finally(() => {
        if (isMounted) setLoadingToken(false);
      });

    return () => {
      isMounted = false;
    };
  }, [token]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password.length < 12) {
      setFormError("Kata sandi harus minimal 12 karakter.");
      return;
    }
    if (password !== confirmPassword) {
      setFormError("Konfirmasi kata sandi tidak cocok.");
      return;
    }

    setSubmitting(true);
    setFormError(null);

    try {
      const res = await acceptInvite({ token, password });
      setSuccess(true);

      setAuth(
        res.access_token,
        res.user,
        res.divisions,
        res.active_division_id,
        false,
        res.user?.is_admin === true
      );

      if (res.active_division_id) {
        await persistActiveDivision(res.active_division_id).catch(() => undefined);
      }

      setTimeout(() => {
        navigate(
          res.divisions?.length > 1 && !res.active_division_id
            ? "/pilih-divisi"
            : "/",
          { replace: true }
        );
      }, 1500);
    } catch (err) {
      setFormError(getApiErrorMessage(err, "Gagal mengaktifkan akun. Silakan coba kembali."));
    } finally {
      setSubmitting(false);
    }
  };

  const isInvite = inviteInfo?.kind === "INVITE";
  const title = isInvite ? "Aktivasi Akun & Buat Kata Sandi" : "Atur Ulang Kata Sandi";

  return (
    <div className="flex min-h-dvh items-center justify-center bg-ground px-5 py-12">
      <div className="w-full max-w-md">
        {/* Header Branding */}
        <div className="text-center mb-6">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-primary text-primary-foreground mb-3">
            <Boxes className="h-6 w-6" />
          </div>
          <h1 className="text-xl font-bold text-ink-12 tracking-tight">PT. Pintu Tiga Raharja</h1>
          <p className="text-xs text-ink-10 mt-1">Platform Rekonsiliasi & Klaim Promosi FMCG</p>
        </div>

        {/* Card Box */}
        <div className="rounded-2xl border border-line bg-panel p-6 sm:p-8">
          {loadingToken ? (
            <div className="flex flex-col items-center justify-center py-8 text-center">
              <Loader2 className="size-8 animate-spin text-primary mb-3" />
              <p className="text-xs text-ink-10">Memvalidasi token keamanan…</p>
            </div>
          ) : tokenError ? (
            <div className="text-center space-y-4">
              <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-red-100 text-red-600 dark:bg-red-950/50 dark:text-red-400">
                <AlertCircle className="size-6" />
              </div>
              <h2 className="text-base font-semibold text-ink-12">Tautan Tidak Valid atau Kadaluarsa</h2>
              <p className="text-xs text-ink-10 leading-relaxed">{tokenError}</p>
              <div className="pt-2">
                <Button
                  variant="primary"
                  fullWidth
                  onClick={() => navigate("/login")}
                >
                  Kembali ke Halaman Login
                </Button>
              </div>
            </div>
          ) : success ? (
            <div className="text-center space-y-4">
              <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-emerald-100 text-emerald-600 dark:bg-emerald-950/50 dark:text-emerald-400">
                <CheckCircle2 className="size-6" />
              </div>
              <h2 className="text-base font-semibold text-ink-12">
                {isInvite ? "Akun Berhasil Diaktifkan!" : "Kata Sandi Berhasil Diperbarui!"}
              </h2>
              <p className="text-xs text-ink-10 leading-relaxed">
                Anda telah otomatis masuk ke sistem. Mengalihkan Anda ke halaman dashboard…
              </p>
              <div className="flex justify-center pt-2">
                <Loader2 className="size-5 animate-spin text-primary" />
              </div>
            </div>
          ) : (
            <div>
              <div className="mb-5">
                <h2 className="text-lg font-semibold text-ink-12">{title}</h2>
                <p className="mt-1 text-xs text-ink-10">
                  Halo <strong className="text-ink-12">{inviteInfo?.full_name}</strong> ({inviteInfo?.email}).
                  Tentukan kata sandi akun Anda untuk melanjutkan.
                </p>
              </div>

              {formError && (
                <div
                  role="alert"
                  className="mb-4 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300"
                >
                  {formError}
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-ink-11 mb-1">
                    Kata Sandi Baru *
                  </label>
                  <div className="relative">
                    <input
                      type={showPassword ? "text" : "password"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Minimal 12 karakter"
                      required
                      autoComplete="new-password"
                      className="h-10 w-full rounded-lg border border-neutral-300 bg-white px-3 pr-10 text-xs text-ink-12 outline-none focus:border-primary focus:ring-1 focus:ring-primary dark:border-neutral-700 dark:bg-neutral-900"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-neutral-400 hover:text-neutral-700 dark:hover:text-neutral-200"
                      tabIndex={-1}
                    >
                      {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                    </button>
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-ink-11 mb-1">
                    Konfirmasi Kata Sandi Baru *
                  </label>
                  <input
                    type={showPassword ? "text" : "password"}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Ulangi kata sandi baru"
                    required
                    autoComplete="new-password"
                    className="h-10 w-full rounded-lg border border-neutral-300 bg-white px-3 text-xs text-ink-12 outline-none focus:border-primary focus:ring-1 focus:ring-primary dark:border-neutral-700 dark:bg-neutral-900"
                  />
                </div>

                {/* Password policy requirements */}
                <div className="rounded-xl border border-neutral-200/80 bg-neutral-50/80 p-3 dark:border-neutral-800 dark:bg-neutral-900/40">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-ink-11">
                    <ShieldCheck className="size-4 text-primary" />
                    Kebijakan Keamanan Kata Sandi
                  </div>
                  <ul className="mt-2 space-y-1 text-[11px] text-ink-10">
                    <li className={password.length >= 12 ? "text-emerald-600 dark:text-emerald-400 font-medium" : ""}>
                      • Minimal 12 karakter (saat ini: {password.length})
                    </li>
                    <li className={password && confirmPassword && password === confirmPassword ? "text-emerald-600 dark:text-emerald-400 font-medium" : ""}>
                      • Kata sandi dan konfirmasi harus cocok
                    </li>
                    <li>• Hindari kata sandi umum atau mudah ditebak</li>
                  </ul>
                </div>

                <Button
                  type="submit"
                  variant="primary"
                  fullWidth
                  disabled={submitting || password.length < 12 || password !== confirmPassword}
                  leftIcon={submitting ? <Loader2 className="size-4 animate-spin" /> : <Lock className="size-4" />}
                  className="mt-2"
                >
                  {submitting ? "Menyimpan…" : isInvite ? "Aktifkan Akun & Masuk" : "Atur Ulang Kata Sandi"}
                </Button>

                <div className="text-center pt-2">
                  <Link
                    to="/login"
                    className="text-xs text-ink-10 hover:text-ink-12 transition-colors"
                  >
                    Batal & kembali ke Login
                  </Link>
                </div>
              </form>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
