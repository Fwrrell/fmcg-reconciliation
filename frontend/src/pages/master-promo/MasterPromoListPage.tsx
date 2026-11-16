import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FileSpreadsheet, Plus, Search } from "lucide-react";
import { Link } from "react-router-dom";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PROMO_TYPE_LABEL } from "@/components/master-promo/formStyles";
import { searchMasterPromos } from "@/services/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

export default function MasterPromoListPage() {
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";
  const [search, setSearch] = useState("");
  const [keyword, setKeyword] = useState("");

  const query = useQuery({
    queryKey: ["master-promo-list", divisionId, keyword],
    enabled: Boolean(divisionId),
    queryFn: () => searchMasterPromos(divisionId, keyword),
  });

  const rows = query.data ?? [];

  return (
    <div>
      <PageHeader
        title="Master Promo"
        description="Kode promo yang sudah tercatat di divisi aktif. Pencarian memakai endpoint master yang sudah ada."
        actions={
          <>
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-ink-10" />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") setKeyword(search.trim());
                }}
                placeholder="Cari kode atau nama promo"
                aria-label="Cari master promo"
                className="h-9 w-64 rounded-lg bg-ink-3 pl-8 pr-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]"
              />
            </div>
            <Link
              to="/promo/master/baru"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] transition-colors hover:bg-[var(--primary-hover)] focus-ring"
            >
              <Plus className="size-4" />
              Buat promo
            </Link>
          </>
        }
      />

      {query.isError ? (
        <ErrorState message={getApiErrorMessage(query.error, "Gagal memuat master promo.")} onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <div className="rounded-xl bg-panel p-6 text-sm text-ink-11 shadow-[var(--shadow-card)]">Memuat master promo…</div>
      ) : rows.length === 0 ? (
        <EmptyState
          title="Belum ada promo yang cocok"
          description="Kode promo terbentuk otomatis saat entri promo disubmit. Coba kata kunci lain atau buat master baru."
          action={
            <Link to="/promo/master/baru" className="inline-flex h-9 items-center rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring">
              Buka form master promo
            </Link>
          }
        />
      ) : (
        <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
          <table className="w-full text-left text-sm">
            <thead className="bg-ink-2 text-xs text-ink-10">
              <tr>
                <th className="whitespace-nowrap px-4 py-2.5 font-normal">Kode</th>
                <th className="whitespace-nowrap px-4 py-2.5 font-normal">Nama promo</th>
                <th className="whitespace-nowrap px-4 py-2.5 font-normal">Jenis</th>
                <th className="whitespace-nowrap px-4 py-2.5 font-normal">Tipe periode</th>
                <th className="whitespace-nowrap px-4 py-2.5 text-right font-normal">Budget DPP</th>
                <th className="whitespace-nowrap px-4 py-2.5 font-normal">Aksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--line)]">
              {rows.map((row) => (
                <tr key={row.id} className="h-[38px] hover:bg-ink-2/60">
                  <td className="whitespace-nowrap px-4 py-2">
                    <Link to={`/promo/master/${row.id}`} state={{ row }} className="text-ink-12 underline-offset-4 hover:underline focus-ring">
                      {row.kode_promo}
                    </Link>
                  </td>
                  <td className="max-w-[300px] px-4 py-2 text-ink-11">
                    <span className="block truncate" title={row.nama_promo}>
                      {row.nama_promo}
                    </span>
                  </td>
                  <td className="whitespace-nowrap px-4 py-2 text-ink-11">{PROMO_TYPE_LABEL[row.jenis_promo] ?? row.jenis_promo}</td>
                  <td className="whitespace-nowrap px-4 py-2 text-ink-11">{row.periode_type === "MONTH" ? "Bulanan" : "Rentang"}</td>
                  <td className="tabular whitespace-nowrap px-4 py-2 text-right text-ink-11">
                    {row.budget_dpp == null ? "–" : `Rp ${row.budget_dpp.toLocaleString("id-ID")}`}
                  </td>
                  <td className="whitespace-nowrap px-4 py-2">
                    <Link
                      to={`/promo/master/${row.id}`}
                      state={{ row }}
                      className="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs text-ink-11 transition-colors hover:bg-ink-3 hover:text-ink-12 focus-ring"
                    >
                      <FileSpreadsheet className="size-3.5" />
                      Detail
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="border-t border-line px-4 py-2 text-xs text-ink-10">{rows.length} promo ditemukan (maksimal 20 dari endpoint pencarian).</p>
        </div>
      )}
    </div>
  );
}
