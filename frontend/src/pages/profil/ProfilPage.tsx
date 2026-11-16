import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { FormField } from "@/components/master-promo/FormField";
import { inputClass } from "@/components/master-promo/formStyles";
import { useAuthStore } from "@/store/useAuthStore";

const ROLE_LABEL: Record<string, string> = {
  DIVISION_ADMIN: "Admin divisi",
  APPROVER: "Approver",
  FINANCE_STAFF: "Staff accounting",
  AUDITOR: "Auditor",
};

export default function ProfilPage() {
  const user = useAuthStore((state) => state.user);
  const divisions = useAuthStore((state) => state.divisions);

  return (
    <div>
      <PageHeader title="Profil & keamanan" description="Data akun Anda dan pengaturan keamanan." />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-sm text-ink-12">Data akun</h2>
          <dl className="mt-3 grid gap-x-6 gap-y-2 sm:grid-cols-2">
            {[
              ["Nama lengkap", user?.full_name ?? "–"],
              ["Username", user?.username ?? "–"],
              ["Status akun", user?.status ?? "–"],
            ].map(([label, value]) => (
              <div key={label} className="flex items-baseline justify-between gap-3 border-b border-line py-1.5">
                <dt className="text-xs text-ink-10">{label}</dt>
                <dd className="text-sm text-ink-12">{value}</dd>
              </div>
            ))}
            <div className="flex items-baseline justify-between gap-3 border-b border-line py-1.5 sm:col-span-2">
              <dt className="text-xs text-ink-10">ID pengguna</dt>
              <dd className="truncate font-mono text-xs text-ink-11" title={user?.id ?? undefined}>
                {user?.id ?? "–"}
              </dd>
            </div>
          </dl>

          <h2 className="mt-5 text-sm text-ink-12">Divisi & peran</h2>
          <ul className="mt-2 overflow-hidden rounded-lg bg-ink-2">
            {divisions.map((division) => (
              <li key={division.id} className="flex items-center justify-between gap-3 border-b border-line px-3 py-2 last:border-b-0">
                <span className="text-sm text-ink-12">
                  {division.label} <span className="text-xs text-ink-10">({division.code})</span>
                </span>
                <span className="text-xs text-ink-11">{ROLE_LABEL[division.role] ?? division.role}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="flex flex-col gap-4">
          <form className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]" onSubmit={(event) => event.preventDefault()}>
            <h2 className="text-sm text-ink-12">Ganti password</h2>
            <p className="mt-1 text-xs text-ink-10">Minimal 12 karakter. Endpoint ganti password belum tersedia.</p>
            <div className="mt-3 flex flex-col gap-3">
              <FormField label="Password saat ini" htmlFor="current-password">
                <input id="current-password" type="password" className={inputClass} autoComplete="current-password" />
              </FormField>
              <FormField label="Password baru" htmlFor="new-password">
                <input id="new-password" type="password" className={inputClass} autoComplete="new-password" />
              </FormField>
              <FormField label="Ulangi password baru" htmlFor="confirm-password">
                <input id="confirm-password" type="password" className={inputClass} autoComplete="new-password" />
              </FormField>
            </div>
            <button
              type="submit"
              disabled
              title="Menunggu API backend"
              className="mt-4 inline-flex h-9 w-full items-center justify-center rounded-lg bg-primary text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
            >
              Simpan password
            </button>
          </form>

          <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
            <h2 className="text-sm text-ink-12">Sesi aktif</h2>
            <div className="mt-2">
              <EmptyState
                title="Daftar sesi belum tersedia"
                description="Endpoint daftar sesi dan pencabutan sesi belum ada di backend."
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
