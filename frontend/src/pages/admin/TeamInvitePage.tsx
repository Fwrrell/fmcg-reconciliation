import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { FormField } from "@/components/master-promo/FormField";
import { inputClass, selectClass } from "@/components/master-promo/formStyles";
import { useAuthStore } from "@/store/useAuthStore";

const ROLES = [
  { value: "FINANCE_STAFF", label: "Staff accounting" },
  { value: "APPROVER", label: "Approver" },
  { value: "DIVISION_ADMIN", label: "Admin divisi" },
  { value: "AUDITOR", label: "Auditor" },
];

export default function TeamInvitePage() {
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const [divisionId, setDivisionId] = useState(activeDivisionId ?? divisions[0]?.id ?? "");

  return (
    <div>
      <PageHeader
        title="Undang anggota"
        description="Form undangan siap dipakai; pengiriman menunggu endpoint undangan di backend."
        actions={
          <Link to="/tim" className="inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm text-ink-11 focus-ring">
            <ArrowLeft className="size-4" />
            Kembali
          </Link>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,560px)_320px]">
        <form className="rounded-xl bg-panel p-5 shadow-[var(--shadow-card)]" onSubmit={(event) => event.preventDefault()}>
          <div className="flex flex-col gap-4">
            <FormField label="Nama lengkap" htmlFor="invite-name">
              <input id="invite-name" name="fullName" className={inputClass} placeholder="Nama sesuai data HR" />
            </FormField>
            <FormField label="Username" htmlFor="invite-username" hint="Huruf kecil, tanpa spasi.">
              <input id="invite-username" name="username" className={inputClass} placeholder="mis. rani.k" />
            </FormField>
            <FormField label="Email" htmlFor="invite-email" hint="Tujuan pengiriman undangan.">
              <input id="invite-email" name="email" type="email" className={inputClass} placeholder="nama@perusahaan.co.id" />
            </FormField>
            <FormField label="Divisi" htmlFor="invite-division">
              <select id="invite-division" name="divisionId" className={selectClass} value={divisionId} onChange={(event) => setDivisionId(event.target.value)}>
                {divisions.map((division) => (
                  <option key={division.id} value={division.id}>
                    {division.label} ({division.code})
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label="Peran" htmlFor="invite-role">
              <select id="invite-role" name="role" className={selectClass} defaultValue="FINANCE_STAFF">
                {ROLES.map((role) => (
                  <option key={role.value} value={role.value}>
                    {role.label}
                  </option>
                ))}
              </select>
            </FormField>
          </div>

          <div className="mt-5 flex items-center gap-2 border-t border-line pt-4">
            <button
              type="submit"
              disabled
              title="Menunggu API backend"
              className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
            >
              Kirim undangan
            </button>
            <Link to="/tim" className="inline-flex h-9 items-center rounded-lg px-3 text-sm text-ink-11 focus-ring">
              Batal
            </Link>
          </div>
        </form>

        <aside className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-xs text-ink-10">Menunggu API backend</h2>
          <ul className="mt-2 flex flex-col gap-1.5 text-sm text-ink-11">
            <li>POST /divisi/&#123;id&#125;/undangan</li>
            <li>GET /divisi/&#123;id&#125;/anggota</li>
            <li>PATCH /divisi/&#123;id&#125;/anggota/&#123;user&#125;</li>
          </ul>
          <p className="mt-3 text-xs text-ink-10">Undangan tidak terkirim sampai endpoint tersedia; tidak ada email yang dikirim dari UI.</p>
        </aside>
      </div>
    </div>
  );
}
