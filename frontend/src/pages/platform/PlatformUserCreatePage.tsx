import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { UserForm } from "@/components/users/UserForm";

/** E4 create/invite user. The form is complete; sending waits for `POST /admin/users`. */
export default function PlatformUserCreatePage() {
  return (
    <div>
      <Link
        to="/platform/pengguna"
        className="mb-3 inline-flex items-center gap-1.5 text-xs text-ink-11 transition-colors hover:text-ink-12 focus-ring"
      >
        <ArrowLeft className="size-3.5" aria-hidden="true" />
        Kembali ke daftar pengguna
      </Link>

      <PageHeader
        title="Buat pengguna"
        description="Undang akun baru dengan satu peran awal. Undangan aktivasi dikirim lewat email."
      />

      <UserForm />
    </div>
  );
}
