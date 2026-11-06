import { useNavigate } from "react-router-dom";
import { Login } from "@/components/ui/login";

export default function LoginPage() {
  const navigate = useNavigate();

  const handleLogin = () => {
    localStorage.setItem('token', 'dummy-token-123');
    navigate('/');
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
      <Login onSubmit={handleLogin} />
    </div>
  )
}
