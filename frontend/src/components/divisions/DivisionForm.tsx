import { useState } from "react";
import { Link } from "react-router-dom";

const FIELD =
  "h-9 w-full rounded-lg bg-ink-3 px-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]";
const LABEL = "mb-1.5 block text-xs text-ink-10";

/** E6 division edit form. UI-only: no `GET/PATCH /divisions/{id}` endpoint, so submit stays disabled. */
export function DivisionForm({ divisionId }: { divisionId: string }) {
  const [label, setLabel] = useState("");
  const [principal, setPrincipal] = useState("");
  const [active, setActive] = useState("");

  return (
    <form className="max-w-[460px]" onSubmit={(event) => event.preventDefault()}>
      <div className="flex flex-col gap-4">
        <div>
          <label htmlFor="division-code" className={LABEL}>
            Kode divisi
          </label>
          <input
            id="division-code"
            value=""
            readOnly
            disabled
            placeholder="Dimuat dari API"
            title="Kode divisi tidak dapat diubah"
            className={`${FIELD} disabled:opacity-60`}
          />
          <p className="mt-1 text-xs text-ink-10">Kode dipakai di laporan dan tidak dapat diubah.</p>
        </div>

        <div>
          <label htmlFor="division-label" className={LABEL}>
            Label divisi
          </label>
          <input
            id="division-label"
            value={label}
            onChange={(event) => setLabel(event.target.value)}
            placeholder="contoh: Divisi A - Area Jakarta"
            className={FIELD}
          />
        </div>

        <div>
          <label htmlFor="division-principal" className={LABEL}>
            Principal
          </label>
          <input
            id="division-principal"
            value={principal}
            onChange={(event) => setPrincipal(event.target.value)}
            placeholder="contoh: PT Sinar Distribusi"
            className={FIELD}
          />
          <p className="mt-1 text-xs text-ink-10">Nama principal yang dipakai divisi ini.</p>
        </div>

        <div>
          <label htmlFor="division-active" className={LABEL}>
            Status
          </label>
          <select id="division-active" value={active} onChange={(event) => setActive(event.target.value)} className={FIELD}>
            <option value="" disabled>
              Pilih status
            </option>
            <option value="true">Aktif</option>
            <option value="false">Nonaktif</option>
          </select>
          <p className="mt-1 text-xs text-ink-10">Divisi nonaktif tidak muncul di pemilih divisi pengguna.</p>
        </div>
      </div>

      <p className="mt-5 rounded-lg bg-[var(--status-review-tint)] px-3 py-2.5 text-xs text-[var(--status-review-text)]">
        Perubahan belum bisa disimpan. Endpoint <span className="font-mono">GET/PATCH /divisions/{divisionId}</span> belum
        tersedia di backend.
      </p>

      <div className="mt-5 flex items-center gap-2">
        <button
          type="submit"
          disabled
          title="Menunggu API backend"
          aria-label="Simpan perubahan (menunggu API backend)"
          className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
        >
          Simpan perubahan
        </button>
        <Link
          to="/platform/divisi"
          className="inline-flex h-9 items-center rounded-lg px-3 text-sm text-ink-11 transition-colors hover:bg-ink-3 hover:text-ink-12 focus-ring"
        >
          Batal
        </Link>
      </div>
    </form>
  );
}
