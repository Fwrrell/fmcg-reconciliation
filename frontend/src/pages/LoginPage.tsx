import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Boxes } from "lucide-react";
import { Login, type LoginFormData } from "@/components/ui/login";
import { api, persistActiveDivision } from "@/services/api";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

export default function LoginPage() {
  const navigate = useNavigate();
  const setAuth = useAuthStore((state) => state.setAuth);

  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const handleSubmit = async (data: LoginFormData) => {
    setIsLoading(true);
    setError(null);

    try {
      const response = await api.post("/auth/login", {
        username: data.username,
        password: data.password,
      });
      const resData = response.data;

      setAuth(
        resData.access_token,
        resData.user,
        resData.divisions,
        resData.active_division_id,
        resData.must_change_password === true,
        resData.user?.is_admin === true,
      );

      // Login reports the active division but only switch-division stores it;
      // without this the first approve/reject/kurasi call is rejected as
      // "milik divisi lain". Runs after setAuth so the call carries the token.
      if (resData.active_division_id) {
        await persistActiveDivision(resData.active_division_id).catch(() => undefined);
      }

      navigate(
        resData.divisions?.length > 1 && !resData.active_division_id
          ? "/pilih-divisi"
          : "/",
        { replace: true }
      );
    } catch (err) {
      setError(getApiErrorMessage(err, "Login gagal. Periksa username dan password."));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex min-h-dvh items-center justify-center bg-ground px-5 py-12">
      <div className="w-full max-w-md">
        <Login
          title="Masuk ke Workspace"
          description="FMCG Reconciliation • PT. Pintu Tiga Raharja"
          logo={
            <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-primary text-primary-foreground">
              <Boxes className="h-6 w-6" />
            </div>
          }
          error={error}
          isLoading={isLoading}
          onSubmit={handleSubmit}
          showSocialLogins={false}
          signUpText=""
        />
        <p className="mt-4 text-center text-xs text-ink-11">
          Lupa password? Hubungi admin divisi atau platform untuk reset.
        </p>
      </div>
    </div>
  );
}
