import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { FormField } from "@/components/master-promo/FormField";
import { inputClass, selectClass } from "@/components/master-promo/formStyles";
import { PROMO_TYPES } from "@/types/promo";

export default function MasterPromoNewPage() {
  const [periodeType, setPeriodeType] = useState<"MONTH" | "RANGE">("MONTH");

  return (
    <div>
      <PageHeader
        title="Buat master promo"
        description="Form siap dipakai, tetapi penyimpanan menunggu endpoint tulis master promo di backend."
        actions={
          <Link to="/promo/master" className="inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm text-ink-11 focus-ring">
            <ArrowLeft className="size-4" />
            Kembali
          </Link>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <form className="rounded-xl bg-panel p-5 shadow-[var(--shadow-card)]" onSubmit={(event) => event.preventDefault()}>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField label="Kode promo" htmlFor="kode-promo" hint="Unik per divisi, huruf besar.">
              <input id="kode-promo" name="kodePromo" className={inputClass} placeholder="mis. FFI-1025" />
            </FormField>

            <FormField label="Jenis promo" htmlFor="jenis-promo">
              <select id="jenis-promo" name="jenisPromo" className={selectClass} defaultValue="OFF_INVOICE">
                {PROMO_TYPES.map((type) => (
                  <option key={type.value} value={type.value}>
                    {type.label}
                  </option>
                ))}
              </select>
            </FormField>

            <div className="sm:col-span-2">
              <FormField label="Nama promo" htmlFor="nama-promo">
                <input id="nama-promo" name="namaPromo" className={inputClass} placeholder="Nama program promo" />
              </FormField>
            </div>

            <FormField label="Tipe periode" htmlFor="periode-type">
              <select
                id="periode-type"
                name="periodeType"
                className={selectClass}
                value={periodeType}
                onChange={(event) => setPeriodeType(event.target.value as "MONTH" | "RANGE")}
              >
                <option value="MONTH">Bulanan</option>
                <option value="RANGE">Rentang tanggal</option>
              </select>
            </FormField>

            {periodeType === "MONTH" ? (
              <FormField label="Periode bulan" htmlFor="periode-month">
                <input id="periode-month" name="periodeMonth" type="month" className={inputClass} />
              </FormField>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                <FormField label="Mulai" htmlFor="periode-start">
                  <input id="periode-start" name="periodeStart" type="date" className={inputClass} />
                </FormField>
                <FormField label="Selesai" htmlFor="periode-end">
                  <input id="periode-end" name="periodeEnd" type="date" className={inputClass} />
                </FormField>
              </div>
            )}

            <FormField label="Budget gross" htmlFor="budget-gross" hint="Rupiah, tanpa titik.">
              <input id="budget-gross" name="budgetGross" inputMode="numeric" className={inputClass} placeholder="0" />
            </FormField>

            <FormField label="PPN" htmlFor="ppn" hint="Persen. Default 11%.">
              <input id="ppn" name="ppn" inputMode="numeric" className={inputClass} placeholder="11" />
            </FormField>

            <label className="flex items-center gap-2 text-sm text-ink-12" htmlFor="claimable">
              <input id="claimable" name="claimable" type="checkbox" className="size-4 rounded bg-ink-3" />
              Bisa di-claim pada tahap berikutnya
            </label>
          </div>

          <div className="mt-5 flex items-center gap-2 border-t border-line pt-4">
            <button
              type="submit"
              disabled
              title="Menunggu API backend"
              className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
            >
              Simpan promo
            </button>
            <Link to="/promo/master" className="inline-flex h-9 items-center rounded-lg px-3 text-sm text-ink-11 focus-ring">
              Batal
            </Link>
            <span className="ml-auto text-xs text-ink-10">Validasi form aktif; penyimpanan belum tersedia.</span>
          </div>
        </form>

        <aside className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-xs text-ink-10">Menunggu API backend</h2>
          <ul className="mt-2 flex flex-col gap-1.5 text-sm text-ink-11">
            <li>POST /promo/master</li>
            <li>PATCH /promo/master/&#123;id&#125;</li>
            <li>GET /promo/master/&#123;id&#125;</li>
          </ul>
          <p className="mt-3 text-xs text-ink-10">
            Selama endpoint belum ada, master promo tetap terbentuk otomatis dari submit entri promo.
          </p>
        </aside>
      </div>
    </div>
  );
}
