import { Link, useLocation, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { MemberStatusPill } from "@/components/team/MemberStatusPill";
import { FormField } from "@/components/master-promo/FormField";
import { selectClass } from "@/components/master-promo/formStyles";
import { useAuthStore } from "@/store/useAuthStore";

type Member = {
  id: string;
  full_name?: string;
  username?: string;
  role?: string;
  status?: string;
};

type LocationState = { member?: Member } | null;

export default function TeamMemberPage() {
  const { id } = useParams<{ id: string }>();
  const member = (useLocation().state as LocationState)?.member;
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const activeDivision = divisions.find((division) => division.id === activeDivisionId);

  if (!member) {
    return (
      <div>
        <PageHeader title="Detail anggota" />
        <EmptyState
          title="Data anggota tidak tersedia"
          description="Buka halaman ini dari daftar Tim & akses. Endpoint detail anggota belum ada di backend."
          action={
            <Link to="/tim" className="inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring">
              Ke daftar tim
            </Link>
          }
        />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title={member.full_name ?? "Anggota tim"}
        description={`Divisi ${activeDivision?.label ?? "-"}${id ? ` · ID ${id.slice(0, 8)}` : ""}`}
        actions={
          <Link to="/tim" className="inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm text-ink-11 focus-ring">
            <ArrowLeft className="size-4" />
            Kembali
          </Link>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <div className="mb-3 flex items-center gap-2">
            <MemberStatusPill status={member.status ?? "ACTIVE"} />
            <span className="text-xs text-ink-10">{member.username ?? "–"}</span>
          </div>

          <FormField label="Peran di divisi" htmlFor="member-role" hint="Perubahan peran belum bisa disimpan.">
            <select id="member-role" className={selectClass} defaultValue={member.role ?? "FINANCE_STAFF"} disabled>
              <option value="FINANCE_STAFF">Staff accounting</option>
              <option value="APPROVER">Approver</option>
              <option value="DIVISION_ADMIN">Admin divisi</option>
              <option value="AUDITOR">Auditor</option>
            </select>
          </FormField>

          <div className="mt-4 flex flex-wrap gap-2 border-t border-line pt-4">
            <button type="button" disabled title="Menunggu API backend" className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60">
              Simpan peran
            </button>
            <button type="button" disabled title="Menunggu API backend" className="inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] disabled:opacity-60">
              Tangguhkan akun
            </button>
            <button type="button" disabled title="Menunggu API backend" className="inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-[var(--status-rejected-text)] shadow-[var(--shadow-button)] disabled:opacity-60">
              Reset password
            </button>
          </div>
        </div>

        <aside className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-xs text-ink-10">Menunggu API backend</h2>
          <ul className="mt-2 flex flex-col gap-1.5 text-sm text-ink-11">
            <li>GET /divisi/&#123;id&#125;/anggota/&#123;user&#125;</li>
            <li>PATCH peran &amp; status</li>
            <li>POST reset password</li>
          </ul>
        </aside>
      </div>
    </div>
  );
}
