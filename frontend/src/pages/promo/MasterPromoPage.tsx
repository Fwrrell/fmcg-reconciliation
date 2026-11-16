import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { searchMasterPromos } from "@/services/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { useAuthStore } from "@/store/useAuthStore";

const PROMO_TYPE_LABEL: Record<string, string> = {
  OFF_INVOICE: "Off invoice",
  ON_INVOICE: "On invoice",
  CASH: "Cash",
  RETUR: "Retur",
  REMOVAL: "Removal",
};

export default function MasterPromoPage() {
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";
  const [search, setSearch] = useState("");
  const [keyword, setKeyword] = useState("");

  const query = useQuery({
    queryKey: ["master-promo", divisionId, keyword],
    enabled: Boolean(divisionId),
    queryFn: () => searchMasterPromos(divisionId, keyword),
  });

  const rows = query.data ?? [];

  return (
    <div>
      <PageHeader
        title="Master Promo"
        description="Daftar kode promo untuk divisi aktif. Pembuatan dan edit master belum tersedia di tahap ini."
        actions={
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
        }
      />

      {query.isError ? (
        <ErrorState message={getApiErrorMessage(query.error, "Gagal memuat master promo.")} onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <div className="rounded-xl bg-panel p-6 text-sm text-ink-11 shadow-[var(--shadow-card)]">Memuat…</div>
      ) : rows.length === 0 ? (
        <EmptyState
          title="Belum ada promo yang cocok"
          description="Kode promo dibuat otomatis saat entri promo disubmit. Coba kata kunci lain."
        />
      ) : (
        <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
          <table className="w-full text-left text-sm">
            <thead className="bg-ink-2 text-xs text-ink-10">
              <tr>
                <th className="px-4 py-2.5 font-normal">Kode</th>
                <th className="px-4 py-2.5 font-normal">Nama promo</th>
                <th className="px-4 py-2.5 font-normal">Jenis</th>
                <th className="px-4 py-2.5 text-right font-normal">Budget (DPP)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--line)]">
              {rows.map((row) => (
                <tr key={row.id} className="h-[38px]">
                  <td className="px-4 py-2 text-ink-12">{row.kode_promo}</td>
                  <td className="px-4 py-2 text-ink-11">{row.nama_promo}</td>
                  <td className="px-4 py-2 text-ink-11">
                    <StatusBadge status={row.jenis_promo} />
                    <span className="ml-2 text-xs text-ink-10">{PROMO_TYPE_LABEL[row.jenis_promo] ?? row.jenis_promo}</span>
                  </td>
                  <td className="tabular px-4 py-2 text-right text-ink-11">
                    {row.budget_dpp == null ? "–" : row.budget_dpp.toLocaleString("id-ID")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
