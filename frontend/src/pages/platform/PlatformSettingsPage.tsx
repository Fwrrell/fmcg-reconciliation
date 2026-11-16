import { PageHeader } from "@/components/common/PageHeader";

const FIELD =
  "h-9 w-full rounded-lg bg-ink-3 px-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]";
const LABEL = "mb-1.5 block text-xs text-ink-10";
const HELP = "mt-1 text-xs text-ink-10";

/** E10 platform settings. Laid out fully, but values and save wait for `/admin/settings`. */
export default function PlatformSettingsPage() {
  return (
    <div>
      <PageHeader
        title="Pengaturan platform"
        description="Nilai global yang dipakai semua divisi. Perubahan berlaku untuk perhitungan berikutnya."
        actions={
          <button
            type="button"
            disabled
            title="Menunggu API backend"
            aria-label="Simpan pengaturan (menunggu API backend)"
            className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
          >
            Simpan pengaturan
          </button>
        }
      />

      <div className="max-w-[560px]">
        <section className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-base text-ink-12">Pajak & biaya</h2>
          <p className="mt-1 text-xs text-ink-11">Dipakai saat menghitung nilai entri dan cap biaya pemindaian AI.</p>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="settings-ppn" className={LABEL}>
                Tarif PPN (%)
              </label>
              <input id="settings-ppn" type="number" min="0" max="100" placeholder="11" className={FIELD} />
            </div>
            <div>
              <label htmlFor="settings-ppn-mode" className={LABEL}>
                PPN termasuk dalam nominal
              </label>
              <select id="settings-ppn-mode" defaultValue="" className={FIELD}>
                <option value="" disabled>
                  Pilih
                </option>
                <option value="true">Ya, nominal sudah termasuk PPN</option>
                <option value="false">Tidak, PPN ditambahkan</option>
              </select>
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="settings-ai-cap" className={LABEL}>
                Cap biaya AI per bulan (Rp)
              </label>
              <input id="settings-ai-cap" type="number" min="0" placeholder="500000" className={FIELD} />
              <p className={HELP}>Pemindaian berhenti menerima berkas baru setelah cap tercapai.</p>
            </div>
          </div>
        </section>

        <section className="mt-3 rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <h2 className="text-base text-ink-12">Retensi & sesi</h2>
          <p className="mt-1 text-xs text-ink-11">Berapa lama data disimpan dan kapan sesi login berakhir.</p>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="settings-audit-retention" className={LABEL}>
                Retensi audit (hari)
              </label>
              <input id="settings-audit-retention" type="number" min="0" placeholder="365" className={FIELD} />
            </div>
            <div>
              <label htmlFor="settings-session" className={LABEL}>
                Masa sesi (menit)
              </label>
              <input id="settings-session" type="number" min="0" placeholder="480" className={FIELD} />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="settings-timezone" className={LABEL}>
                Zona waktu
              </label>
              <select id="settings-timezone" defaultValue="" className={FIELD}>
                <option value="" disabled>
                  Pilih zona waktu
                </option>
                <option value="Asia/Jakarta">WIB (Asia/Jakarta)</option>
                <option value="Asia/Makassar">WITA (Asia/Makassar)</option>
                <option value="Asia/Jayapura">WIT (Asia/Jayapura)</option>
              </select>
            </div>
          </div>
        </section>

        <p className="mt-4 rounded-lg bg-[var(--status-review-tint)] px-3 py-2.5 text-xs text-[var(--status-review-text)]">
          Pengaturan belum bisa dimuat atau disimpan. Endpoint <span className="font-mono">GET/PATCH /admin/settings</span>{" "}
          belum tersedia di backend.
        </p>
      </div>
    </div>
  );
}
