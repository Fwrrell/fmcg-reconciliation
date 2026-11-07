import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AxiosError } from "axios";
import { Login, type LoginFormData } from "@/components/ui/login";
import { api } from "@/services/api";
import { useAuthStore } from "@/store/useAuthStore";

export default function LoginPage() {
  const navigate = useNavigate();
  const setAuth = useAuthStore((state) => state.setAuth);
  const openDivisionModal = useAuthStore((state) => state.openDivisionModal);

  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const handleLogin = async (credentials: LoginFormData) => {
    setIsLoading(true);
    setError(null);

    try {
      const response = await api.post("/auth/login", {
        username: credentials.username,
        password: credentials.password,
      });

      const data = response.data;

      setAuth(
        data.access_token,
        data.user,
        data.divisions,
        data.active_division_id,
      );

      if (data.divisions?.length > 1) {
        openDivisionModal();
      }

      navigate("/", { replace: true });
    } catch (err) {
      if (err instanceof AxiosError && err.response) {
        setError(
          err.response.data?.error?.message || "Login failed. Please try again.",
        );
      } else {
        setError(
          "The server is currently unreachable. Please check your connection.",
        );
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
      <Login onSubmit={handleLogin} isLoading={isLoading} error={error} />
    </div>
  );
}
