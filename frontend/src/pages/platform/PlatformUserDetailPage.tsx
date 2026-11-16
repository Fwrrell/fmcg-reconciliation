import { Link, useParams } from "react-router-dom";
import { ArrowLeft, KeyRound, UserCog } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

const ROLE_COLUMNS = ["Divisi", "Peran", "Status"];

/** E3 user detail + per-division roles. UI-only: `GET /admin/users/{id}` is not implemented. */
export default function PlatformUserDetailPage() {
  const { id } = useParams<{ id: string }>();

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
        title="Detail pengguna"
        description={`ID pengguna: ${id ?? "-"}. Data akun dan peran dimuat dari endpoint admin yang belum tersedia.`}
        actions={
          <>
            <button
              type="button"
              disabled
              title="Menunggu API backend"
              aria-label="Ubah status akun (menunggu API backend)"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
            >
              <UserCog className="size-4" aria-hidden="true" />
              Ubah status
            </button>
            <button
              type="button"
              disabled
              title="Menunggu API backend"
              aria-label="Reset password (menunggu API backend)"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] disabled:opacity-60"
            >
              <KeyRound className="size-4" aria-hidden="true" />
              Reset password
            </button>
          </>
        }
      />

      <div className="grid gap-3 lg:grid-cols-2">
        <section className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-base text-ink-12">Identitas</h2>
          <div className="mt-2">
            <EmptyState
              title="Data pengguna belum tersedia"
              description="Endpoint GET /admin/users/{id} belum ada. Halaman ini disiapkan untuk menampilkan nama, username, email, dan status akun."
            />
          </div>
        </section>

        <section className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-base text-ink-12">Peran per divisi</h2>
          <div className="mt-2 overflow-hidden rounded-lg bg-panel shadow-[var(--shadow-table)]">
            <table className="w-full text-left text-sm">
              <thead className="bg-ink-2 text-xs text-ink-10">
                <tr>
                  {ROLE_COLUMNS.map((column) => (
                    <th key={column} className="whitespace-nowrap px-4 py-2.5 font-normal">
                      {column}
                    </th>
                  ))}
                </tr>
              </thead>
            </table>
            <EmptyState
              title="Belum ada data peran"
              description="Satu pengguna boleh punya peran berbeda di tiap divisi. Daftar ini akan muncul setelah endpoint admin tersedia."
            />
          </div>
        </section>
      </div>

      <p className="mt-3 text-xs text-ink-10">
        Menunggu API backend: GET /admin/users/&#123;id&#125;, GET /admin/users/&#123;id&#125;/divisions, PATCH /admin/users/&#123;id&#125;.
      </p>
    </div>
  );
}
