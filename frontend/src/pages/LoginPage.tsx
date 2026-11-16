import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { api, persistActiveDivision } from "@/services/api";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

export default function LoginPage() {
  const navigate = useNavigate();
  const setAuth = useAuthStore((state) => state.setAuth);

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsLoading(true);
    setError(null);

    try {
      const response = await api.post("/auth/login", { username, password });
      const data = response.data;

      setAuth(
        data.access_token,
        data.user,
        data.divisions,
        data.active_division_id,
        data.must_change_password === true,
        data.user?.is_admin === true,
      );

      // Login reports the active division but only switch-division stores it;
      // without this the first approve/reject/kurasi call is rejected as
      // "milik divisi lain". Runs after setAuth so the call carries the token.
      if (data.active_division_id) {
        await persistActiveDivision(data.active_division_id).catch(() => undefined);
      }

      navigate(data.divisions?.length > 1 && !data.active_division_id ? "/pilih-divisi" : "/", { replace: true });
    } catch (err) {
      setError(getApiErrorMessage(err, "Login gagal. Periksa username dan password."));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex min-h-dvh items-center justify-center bg-ground px-5 py-12">
      <div className="w-full max-w-[400px]">
        <div className="mb-6">
          <p className="text-xs text-ink-10">FMCG Reconciliation</p>
          <h1 className="mt-1 text-xl text-ink-12">Masuk ke workspace</h1>
          <p className="mt-1 text-sm text-ink-11">Gunakan akun yang diberikan admin divisi Anda.</p>
        </div>

        <form onSubmit={handleSubmit} className="rounded-xl bg-panel p-5 shadow-[var(--shadow-card)]">
          <label className="block text-xs text-ink-11" htmlFor="username">
            Username
          </label>
          <input
            id="username"
            name="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
            className="mt-1 h-9 w-full rounded-lg bg-ink-3 px-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]"
            placeholder="mis. staff.ffi"
          />

          <label className="mt-4 block text-xs text-ink-11" htmlFor="password">
            Password
          </label>
          <input
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            className="mt-1 h-9 w-full rounded-lg bg-ink-3 px-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]"
            placeholder="Password"
          />

          {error && (
            <p role="alert" className="mt-4 rounded-lg bg-[var(--status-rejected-tint)] px-3 py-2 text-xs text-[var(--status-rejected-text)]">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={isLoading}
            className="mt-5 inline-flex h-9 w-full items-center justify-center gap-2 rounded-lg bg-primary text-sm text-primary-foreground shadow-[var(--shadow-primary)] transition-colors hover:bg-[var(--primary-hover)] focus-ring disabled:opacity-60"
          >
            {isLoading && <Loader2 className="size-4 animate-spin" />}
            {isLoading ? "Memeriksa…" : "Masuk"}
          </button>
        </form>

        <p className="mt-4 text-xs text-ink-11">Lupa password? Hubungi admin divisi untuk reset.</p>
      </div>
    </div>
  );
}
