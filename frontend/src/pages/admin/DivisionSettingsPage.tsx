import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { FormField } from "@/components/master-promo/FormField";
import { inputClass } from "@/components/master-promo/formStyles";
import { useAuthStore } from "@/store/useAuthStore";

export default function DivisionSettingsPage() {
  const divisions = useAuthStore((state) => state.divisions);
  const activeDivisionId = useAuthStore((state) => state.activeDivisionId);
  const activeDivision = divisions.find((division) => division.id === activeDivisionId);

  return (
    <div>
      <PageHeader
        title="Pengaturan divisi"
        description="Label, principal, dan status aktif divisi. Penyimpanan menunggu endpoint pengaturan divisi."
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
            <FormField label="Kode divisi" htmlFor="division-code" hint="Dipakai di kode promo dan export.">
              <input id="division-code" className={inputClass} defaultValue={activeDivision?.code ?? ""} readOnly />
            </FormField>
            <FormField label="Label divisi" htmlFor="division-label">
              <input id="division-label" className={inputClass} defaultValue={activeDivision?.label ?? ""} />
            </FormField>
            <FormField label="Principal" htmlFor="division-principal" hint="Nama principal pemilik program promo.">
              <input id="division-principal" className={inputClass} placeholder="Belum ada data" />
            </FormField>
            <label className="flex items-center gap-2 text-sm text-ink-12" htmlFor="division-active">
              <input id="division-active" type="checkbox" className="size-4 rounded bg-ink-3" defaultChecked />
              Divisi aktif dan bisa dipilih user
            </label>
          </div>

          <div className="mt-5 flex items-center gap-2 border-t border-line pt-4">
            <button type="submit" disabled title="Menunggu API backend" className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60">
              Simpan pengaturan
            </button>
            <Link to="/tim" className="inline-flex h-9 items-center rounded-lg px-3 text-sm text-ink-11 focus-ring">
              Batal
            </Link>
          </div>
        </form>

        <aside className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-xs text-ink-10">Menunggu API backend</h2>
          <ul className="mt-2 flex flex-col gap-1.5 text-sm text-ink-11">
            <li>PATCH /divisi/&#123;id&#125;</li>
            <li>GET /divisions</li>
          </ul>
          <p className="mt-3 text-xs text-ink-10">Perubahan label/principal saat ini hanya bisa lewat database.</p>
        </aside>
      </div>
    </div>
  );
}
