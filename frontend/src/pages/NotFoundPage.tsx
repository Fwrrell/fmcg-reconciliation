import { Link } from "react-router-dom";
import { EmptyState } from "@/components/common/EmptyState";

export default function NotFoundPage() {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-ground px-5">
      <div className="w-full max-w-[440px]">
        <EmptyState
          title="Halaman tidak ditemukan"
          description="Alamat yang Anda buka tidak tersedia atau sudah dipindahkan."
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
