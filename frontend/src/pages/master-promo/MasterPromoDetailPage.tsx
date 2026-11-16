import { Link, useLocation, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { PROMO_TYPE_LABEL } from "@/components/master-promo/formStyles";
import type { MasterPromo } from "@/types/promo";

type LocationState = { row?: MasterPromo } | null;

export default function MasterPromoDetailPage() {
  const { id } = useParams<{ id: string }>();
  const state = useLocation().state as LocationState;
  const promo = state?.row;

  if (!promo) {
    return (
      <div>
        <PageHeader title="Detail master promo" />
        <EmptyState
          title="Data promo tidak tersedia"
          description="Buka detail dari daftar Master Promo. Endpoint detail master promo belum tersedia di backend, jadi halaman ini hanya menampilkan data dari daftar."
          action={
            <Link to="/promo/master" className="inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring">
              Ke daftar master promo
            </Link>
          }
        />
      </div>
    );
  }

  const rows: Array<[string, string]> = [
    ["Kode promo", promo.kode_promo],
    ["Nama promo", promo.nama_promo],
    ["Jenis", PROMO_TYPE_LABEL[promo.jenis_promo] ?? promo.jenis_promo],
    ["Tipe periode", promo.periode_type === "MONTH" ? "Bulanan" : "Rentang tanggal"],
    ["Budget DPP", promo.budget_dpp == null ? "–" : `Rp ${promo.budget_dpp.toLocaleString("id-ID")}`],
    ["ID promo", id ?? promo.id],
  ];

  return (
    <div>
      <PageHeader
        title={promo.kode_promo}
        description={promo.nama_promo}
        actions={
          <Link to="/promo/master" className="inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm text-ink-11 focus-ring">
            <ArrowLeft className="size-4" />
            Kembali
          </Link>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
          <div className="mb-3 flex items-center gap-2 text-xs text-ink-10">
            <span>Jenis: {PROMO_TYPE_LABEL[promo.jenis_promo] ?? promo.jenis_promo}</span>
          </div>
          <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
            {rows.map(([label, value]) => (
              <div key={label} className="flex items-baseline justify-between gap-3 border-b border-line py-1.5">
                <dt className="text-xs text-ink-10">{label}</dt>
                <dd className="text-sm text-ink-12">{value}</dd>
              </div>
            ))}
          </dl>
        </div>

        <aside className="flex flex-col gap-4">
          <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
            <h2 className="text-xs text-ink-10">Alias promo</h2>
            <p className="mt-1 text-sm text-ink-11">Belum tersedia. Endpoint alias master promo belum ada.</p>
          </div>
          <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
            <h2 className="text-xs text-ink-10">Entri terkait</h2>
            <p className="mt-1 text-sm text-ink-11">
              Daftar entri per promo belum bisa difilter per master. Gunakan{" "}
              <Link to="/promo/monitoring" className="text-ink-12 underline underline-offset-4">
                Monitoring
              </Link>{" "}
              dengan pencarian kode promo.
            </p>
          </div>
          <div className="rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
            <h2 className="text-xs text-ink-10">Ubah master promo</h2>
            <p className="mt-1 text-sm text-ink-11">Edit master promo menunggu endpoint tulis backend.</p>
            <button
              type="button"
              disabled
              title="Menunggu API backend"
              className="mt-3 inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] disabled:opacity-60"
            >
              Edit promo
            </button>
          </div>
        </aside>
      </div>
    </div>
  );
}
