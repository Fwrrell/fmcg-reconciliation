import { Link } from "react-router-dom";
import { EmptyState } from "@/components/common/EmptyState";

export default function ForbiddenPage() {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-ground px-5">
      <div className="w-full max-w-[440px]">
        <EmptyState
          title="Anda tidak berhak membuka halaman ini"
          description="Halaman ini memerlukan peran berbeda di divisi aktif. Ganti divisi atau hubungi admin."
          action={
            <Link to="/" className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground focus-ring">
              Kembali ke dasbor
            </Link>
          }
        />
      </div>
    </div>
  );
}
