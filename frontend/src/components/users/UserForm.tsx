import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuthStore } from "@/store/useAuthStore";

const ROLE_OPTIONS = [
  { value: "DIVISION_ADMIN", label: "Admin divisi" },
  { value: "APPROVER", label: "Approver" },
  { value: "FINANCE_STAFF", label: "Staff accounting" },
  { value: "AUDITOR", label: "Auditor" },
];

const FIELD =
  "h-9 w-full rounded-lg bg-ink-3 px-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]";
const LABEL = "mb-1.5 block text-xs text-ink-10";

/** E4 invitation form. Fully laid out but submit is disabled: `POST /admin/users` does not exist yet. */
export function UserForm() {
  const divisions = useAuthStore((state) => state.divisions);
  const [fullName, setFullName] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [divisionId, setDivisionId] = useState("");
  const [role, setRole] = useState("");

  return (
    <form className="max-w-[460px]" onSubmit={(event) => event.preventDefault()}>
      <div className="flex flex-col gap-4">
        <div>
          <label htmlFor="user-full-name" className={LABEL}>
            Nama lengkap
          </label>
          <input
            id="user-full-name"
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
            placeholder="Nama sesuai absensi"
            className={FIELD}
          />
        </div>

        <div>
          <label htmlFor="user-username" className={LABEL}>
            Username
          </label>
          <input
            id="user-username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="contoh: budi.santoso"
            className={FIELD}
          />
          <p className="mt-1 text-xs text-ink-10">Dipakai untuk login. Tidak bisa diubah setelah akun aktif.</p>
        </div>

        <div>
          <label htmlFor="user-email" className={LABEL}>
            Email
          </label>
          <input
            id="user-email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="nama@perusahaan.co.id"
            className={FIELD}
          />
          <p className="mt-1 text-xs text-ink-10">Undangan aktivasi dikirim ke alamat ini.</p>
        </div>

        <div>
          <label htmlFor="user-division" className={LABEL}>
            Divisi pertama
          </label>
          <select
            id="user-division"
            value={divisionId}
            onChange={(event) => setDivisionId(event.target.value)}
            className={FIELD}
          >
            <option value="">Pilih divisi</option>
            {divisions.map((division) => (
              <option key={division.id} value={division.id}>
                {division.label} ({division.code})
              </option>
            ))}
          </select>
          {divisions.length === 0 && (
            <p className="mt-1 text-xs text-ink-10">Belum ada divisi yang bisa dipilih dari akun Anda.</p>
          )}
        </div>

        <div>
          <label htmlFor="user-role" className={LABEL}>
            Peran di divisi
          </label>
          <select id="user-role" value={role} onChange={(event) => setRole(event.target.value)} className={FIELD}>
            <option value="" disabled>
              Pilih peran
            </option>
            {ROLE_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <p className="mt-5 rounded-lg bg-[var(--status-review-tint)] px-3 py-2.5 text-xs text-[var(--status-review-text)]">
        Form ini belum mengirim data. Endpoint <span className="font-mono">POST /admin/users</span> belum tersedia di backend.
      </p>

      <div className="mt-5 flex items-center gap-2">
        <button
          type="submit"
          disabled
          title="Menunggu API backend"
          aria-label="Kirim undangan (menunggu API backend)"
          className="inline-flex h-9 items-center rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] disabled:opacity-60"
        >
          Kirim undangan
        </button>
        <Link
          to="/platform/pengguna"
          className="inline-flex h-9 items-center rounded-lg px-3 text-sm text-ink-11 transition-colors hover:bg-ink-3 hover:text-ink-12 focus-ring"
        >
          Batal
        </Link>
      </div>
    </form>
  );
}
