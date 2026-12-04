import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FileSpreadsheet,
  Filter,
  Info,
  Search,
  Wallet,
} from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { StatusBadge, statusLabel } from "@/components/common/StatusBadge";
import { DataTable, type DataTableColumn } from "@/components/easyui/data-table";
import {
  Sheet,
  SheetBody,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/easyui/sheet";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { SearchableSelect } from "@/components/ui/searchable-select";
import {
  downloadAgingExcel,
  downloadBukuBesarExcel,
  getAging,
  getAgingDetail,
  getSelisihDefinisi,
} from "@/services/rekap";
import { searchMasterPromos } from "@/services/promo";
import type {
  AgingDetailKind,
  AgingDetailRow,
  AgingRow,
  AgingStatus,
} from "@/types/finance";
import { formatRupiah } from "@/lib/promo";
import { getApiErrorMessage } from "@/lib/errors";
import { can } from "@/lib/permissions";
import { useRole } from "@/app/guards";
import { useAuthStore } from "@/store/useAuthStore";

interface AgingTableRow extends AgingRow {
  id: string;
}

const DEFAULT_STATUS_ORDER: AgingStatus[] = [
  "SELESAI",
  "SUDAH_CN_BELUM_DIPAKAI",
  "SUDAH_CLAIM_BELUM_CN",
  "BELUM_CLAIM",
];

const SOURCE_LABELS: Record<AgingDetailKind, string> = {
  realisasi: "Realisasi",
  claim: "Klaim",
  credit_note: "Credit Note",
  cn_usage: "Pemakaian CN",
};

function detailRouteFor(kind: AgingDetailKind, id: string): string {
  if (kind === "realisasi") return `/realisasi/${id}`;
  if (kind === "claim") return `/claim/${id}`;
  if (kind === "credit_note") return `/cn/${id}`;
  return `/cn-terpakai/${id}`;
}

function statusIcon(status: AgingStatus) {
  if (status === "SELESAI") return <CheckCircle2 className="size-4 text-emerald-500" />;
  if (status === "SUDAH_CN_BELUM_DIPAKAI") return <Wallet className="size-4 text-neutral-500" />;
  if (status === "SUDAH_CLAIM_BELUM_CN") return <Clock className="size-4 text-amber-500" />;
  return <AlertTriangle className="size-4 text-red-500" />;
}

export default function RekapAgingPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeDivisionId = useAuthStore((s) => s.activeDivisionId);
  const role = useRole();
  const canExport = can(role, "rekap.export");

  const periodeFrom = searchParams.get("periode_from") || "";
  const periodeTo = searchParams.get("periode_to") || "";
  const promoId = searchParams.get("promo_id") || "";
  const statusFilter = (searchParams.get("status") as AgingStatus | null) || "";
  const q = searchParams.get("q") || "";

  const [exportingAging, setExportingAging] = useState(false);
  const [exportingLedger, setExportingLedger] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const [drilldownTarget, setDrilldownTarget] = useState<{
    status: AgingStatus;
    promoId?: string;
    periode?: string;
    title: string;
  } | null>(null);

  const updateFilter = (key: string, value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) {
      next.set(key, value);
    } else {
      next.delete(key);
    }
    setSearchParams(next, { replace: true });
  };

  const promosQuery = useQuery({
    queryKey: ["aging-promo-options", activeDivisionId],
    enabled: Boolean(activeDivisionId),
    queryFn: () => searchMasterPromos(activeDivisionId ?? "", ""),
  });

  const agingQuery = useQuery({
    queryKey: [
      "rekap-aging",
      activeDivisionId,
      periodeFrom,
      periodeTo,
      promoId,
      statusFilter,
      q,
    ],
    enabled: Boolean(activeDivisionId),
    queryFn: () =>
      getAging({
        division_id: activeDivisionId || undefined,
        periode_from: periodeFrom || undefined,
        periode_to: periodeTo || undefined,
        promo_id: promoId || undefined,
        status: statusFilter || undefined,
        q: q.trim() || undefined,
        size: 100,
      }),
  });

  const selisihQuery = useQuery({
    queryKey: ["rekap-selisih-definisi", activeDivisionId, periodeFrom, periodeTo],
    enabled: Boolean(activeDivisionId),
    queryFn: () =>
      getSelisihDefinisi({
        division_id: activeDivisionId || undefined,
        periode_from: periodeFrom || undefined,
        periode_to: periodeTo || undefined,
      }),
  });

  const drilldownQuery = useQuery({
    queryKey: [
      "rekap-aging-detail",
      activeDivisionId,
      drilldownTarget?.status,
      drilldownTarget?.promoId,
      drilldownTarget?.periode,
      periodeFrom,
      periodeTo,
    ],
    enabled: Boolean(activeDivisionId && drilldownTarget),
    queryFn: () =>
      getAgingDetail({
        division_id: activeDivisionId || undefined,
        status: drilldownTarget?.status,
        promo_id: drilldownTarget?.promoId || promoId || undefined,
        periode_from: drilldownTarget?.periode || periodeFrom || undefined,
        periode_to: drilldownTarget?.periode || periodeTo || undefined,
        size: 100,
      }),
  });

  const tableRows = useMemo<AgingTableRow[]>(() => {
    const raw = agingQuery.data?.data ?? [];
    return raw.map((r) => ({
      ...r,
      id: `${r.promo_id}-${r.periode}`,
    }));
  }, [agingQuery.data?.data]);

  const summary = agingQuery.data?.summary;
  const hasComputedData = Boolean(summary && tableRows.length > 0);
  const statusCards = useMemo(() => {
    if (summary?.statuses?.length) return summary.statuses;
    return DEFAULT_STATUS_ORDER.map((status) => ({
      status,
      label: statusLabel(status),
      jumlah: 0,
      nilai: 0,
    }));
  }, [summary]);

  const anomalies = summary?.anomali ?? [];
  const selisihRows = selisihQuery.data?.data ?? [];

  const handleExportAging = async () => {
    setExportingAging(true);
    setExportError(null);
    try {
      await downloadAgingExcel({
        division_id: activeDivisionId || undefined,
        periode_from: periodeFrom || undefined,
        periode_to: periodeTo || undefined,
        promo_id: promoId || undefined,
        status: statusFilter || undefined,
        q: q.trim() || undefined,
      });
    } catch (err) {
      setExportError(getApiErrorMessage(err, "Gagal mengekspor Rekap Aging."));
    } finally {
      setExportingAging(false);
    }
  };

  const handleExportBukuBesar = async () => {
    setExportingLedger(true);
    setExportError(null);
    try {
      await downloadBukuBesarExcel({
        division_id: activeDivisionId || undefined,
        periode_from: periodeFrom || undefined,
        periode_to: periodeTo || undefined,
      });
    } catch (err) {
      setExportError(getApiErrorMessage(err, "Gagal mengekspor Buku Besar."));
    } finally {
      setExportingLedger(false);
    }
  };

  const formatMetric = (value: number | undefined, hasSource: boolean) => {
    if (agingQuery.isLoading) return "…";
    if (!hasSource || value === undefined || value === null) return "—";
    return formatRupiah(value);
  };

  const columns = useMemo<DataTableColumn<AgingTableRow>[]>(
    () => [
      {
        key: "kode_promo",
        header: "Program Promo",
        primary: true,
        accessor: (r) => r.kode_promo,
        width: "210px",
        cell: (r) => (
          <div>
            <div className="font-mono text-xs font-bold text-neutral-900 dark:text-neutral-100">
              {r.kode_promo}
            </div>
            <div className="line-clamp-1 text-xs text-neutral-500">{r.nama_promo}</div>
          </div>
        ),
      },
      {
        key: "periode",
        header: "Periode",
        accessor: (r) => r.periode,
        width: "95px",
        cell: (r) => <span className="font-mono text-xs">{r.periode}</span>,
      },
      {
        key: "status_aging",
        header: "Status Aging",
        accessor: (r) => r.status_aging,
        width: "190px",
        cell: (r) => <StatusBadge status={r.status_aging} />,
      },
      {
        key: "nilai_tertahan",
        header: "Nilai Tertahan",
        accessor: (r) => r.nilai_tertahan,
        align: "right",
        width: "160px",
        cell: (r) => (
          <button
            type="button"
            onClick={() =>
              setDrilldownTarget({
                status: r.status_aging,
                promoId: r.promo_id,
                periode: r.periode,
                title: `${r.kode_promo} (${r.periode}) — ${statusLabel(r.status_aging)}`,
              })
            }
            className="font-mono text-xs font-bold text-primary-600 underline-offset-4 hover:underline dark:text-primary-400"
            title="Lihat transaksi pembentuk angka ini"
          >
            {formatRupiah(r.nilai_tertahan)}
          </button>
        ),
      },
      {
        key: "realisasi_total",
        header: "Realisasi",
        accessor: (r) => r.realisasi_total,
        align: "right",
        width: "145px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {r.realisasi_total > 0 ? formatRupiah(r.realisasi_total) : "—"}
          </span>
        ),
      },
      {
        key: "claim_total",
        header: "Claim",
        accessor: (r) => r.claim_total,
        align: "right",
        width: "145px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {r.claim_total > 0 ? formatRupiah(r.claim_total) : "—"}
          </span>
        ),
      },
      {
        key: "cn_total",
        header: "CN",
        accessor: (r) => r.cn_total,
        align: "right",
        width: "145px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {r.cn_total > 0 ? formatRupiah(r.cn_total) : "—"}
          </span>
        ),
      },
      {
        key: "cn_terpakai",
        header: "CN Terpakai",
        accessor: (r) => r.cn_terpakai,
        align: "right",
        width: "145px",
        cell: (r) => (
          <span className="font-mono text-xs text-neutral-700 dark:text-neutral-300">
            {r.cn_terpakai > 0 ? formatRupiah(r.cn_terpakai) : "—"}
          </span>
        ),
      },
    ],
    [],
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <PageHeader
          title="Sisa Piutang Program (Aging)"
          description="Pantau posisi dana promo yang masih tertahan di setiap proses, mulai dari realisasi, claim, Credit Note, hingga pemakaian CN."
        />
        {canExport && (
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              onClick={() => void handleExportBukuBesar()}
              isLoading={exportingLedger}
              loadingText="Menyiapkan…"
              leftIcon={<FileSpreadsheet className="size-4" />}
            >
              Ekspor Buku Besar
            </Button>
            <Button
              onClick={() => void handleExportAging()}
              isLoading={exportingAging}
              loadingText="Menyiapkan…"
              leftIcon={<Download className="size-4" />}
            >
              Ekspor
            </Button>
          </div>
        )}
      </div>

      {exportError && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300"
        >
          {exportError}
        </div>
      )}

      {/* 4 Status Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {statusCards.map((card) => {
          const isSelected = statusFilter === card.status;
          const cardHasValue = Boolean(summary && (hasComputedData || card.jumlah > 0));
          return (
            <button
              key={card.status}
              type="button"
              onClick={() =>
                setDrilldownTarget({
                  status: card.status,
                  title: `${card.label} — Rincian Transaksi`,
                })
              }
              className={`rounded-xl border bg-white p-4 text-left shadow-xs transition hover:border-primary-400 dark:bg-neutral-900 ${
                isSelected
                  ? "border-primary-500 ring-1 ring-primary-500/30"
                  : "border-neutral-200/80 dark:border-neutral-800"
              }`}
            >
              <div className="flex items-center justify-between gap-2 text-neutral-500">
                <StatusBadge status={card.status} />
                {statusIcon(card.status)}
              </div>
              <div className="mt-3 font-mono text-xl font-bold text-neutral-900 dark:text-white">
                {formatMetric(card.nilai, cardHasValue)}
              </div>
              <div className="mt-1 flex items-center justify-between text-xs text-neutral-500">
                <span>
                  {cardHasValue ? `${card.jumlah} program & periode` : "Belum tersedia"}
                </span>
                <span className="text-[11px] font-medium text-primary-600 dark:text-primary-400">
                  Rincian →
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {/* Anomaly Chips — kept separate from status totals */}
      <div className="rounded-xl border border-amber-200/80 bg-amber-50/50 p-4 dark:border-amber-900/40 dark:bg-amber-950/20">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertTriangle className="size-4 text-amber-600 dark:text-amber-400" />
            <h2 className="text-xs font-semibold text-neutral-900 dark:text-neutral-100">
              Anomali Data (Di Luar Total Status)
            </h2>
          </div>
          <span className="text-xs font-medium text-neutral-600 dark:text-neutral-400">
            Total temuan: {summary ? summary.anomali_count : "—"}
          </span>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          {anomalies.length === 0 ? (
            <span className="text-xs text-neutral-500">
              {agingQuery.isLoading ? "Memuat pemeriksaan anomali…" : "Belum tersedia"}
            </span>
          ) : (
            anomalies.map((anom) => (
              <div
                key={anom.kode}
                className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs ${
                  anom.jumlah > 0
                    ? "border-amber-300 bg-amber-100/80 text-amber-900 dark:border-amber-700/60 dark:bg-amber-900/40 dark:text-amber-200"
                    : "border-neutral-200 bg-white text-neutral-600 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-400"
                }`}
              >
                <StatusBadge status="ANOMALI" className="h-5 px-2 text-[10px]" />
                <span className="font-medium">{anom.label}:</span>
                <span className="font-mono font-semibold">{anom.jumlah}</span>
                {anom.jumlah > 0 && (
                  <span className="font-mono text-[11px] opacity-80">
                    ({formatRupiah(anom.nilai)})
                  </span>
                )}
              </div>
            ))
          )}
        </div>
      </div>

      {/* Filters mirrored into URL */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-neutral-200/80 bg-white p-3 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex flex-1 flex-wrap items-center gap-2">
          <div className="relative min-w-[200px] flex-1 max-w-xs">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-neutral-400" />
            <Input
              placeholder="Cari kode promo atau nama..."
              value={q}
              onChange={(e) => updateFilter("q", e.target.value)}
              className="pl-9 text-xs"
            />
          </div>

          <div className="flex items-center gap-1.5">
            <Filter className="size-4 text-neutral-400" />
            <Input
              type="month"
              aria-label="Periode mulai"
              value={periodeFrom}
              onChange={(e) => updateFilter("periode_from", e.target.value)}
              className="w-36 text-xs"
            />
            <span className="text-xs text-neutral-400">s/d</span>
            <Input
              type="month"
              aria-label="Periode akhir"
              value={periodeTo}
              onChange={(e) => updateFilter("periode_to", e.target.value)}
              className="w-36 text-xs"
            />
          </div>

          <div className="w-60">
            <SearchableSelect
              aria-label="Filter Promo"
              allowEmpty
              emptyLabel="Semua Promo"
              placeholder="Semua Promo"
              searchPlaceholder="Cari kode / nama promo..."
              value={promoId}
              onChange={(val) => updateFilter("promo_id", val)}
              options={(promosQuery.data ?? []).map((p) => ({
                value: p.id,
                label: p.kode_promo,
                sublabel: p.nama_promo,
                keywords: `${p.kode_promo} ${p.nama_promo}`,
              }))}
            />
          </div>

          <select
            aria-label="Filter Status Aging"
            value={statusFilter}
            onChange={(e) => updateFilter("status", e.target.value)}
            className="h-9 rounded-lg border border-neutral-200 bg-white px-3 text-xs text-neutral-700 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200"
          >
            <option value="">Semua Status</option>
            {DEFAULT_STATUS_ORDER.map((st) => (
              <option key={st} value={st}>
                {statusLabel(st)}
              </option>
            ))}
          </select>
        </div>

        <div className="text-xs text-neutral-500">
          Menampilkan{" "}
          <span className="font-semibold text-neutral-800 dark:text-neutral-200">
            {tableRows.length}
          </span>{" "}
          baris
        </div>
      </div>

      {/* Main Table */}
      {agingQuery.isError ? (
        <ErrorState
          message={getApiErrorMessage(agingQuery.error, "Gagal memuat data aging.")}
          onRetry={() => void agingQuery.refetch()}
        />
      ) : tableRows.length === 0 && !agingQuery.isLoading ? (
        <EmptyState
          title="Tidak Ada Dana Program Tertahan"
          description="Belum ada transaksi program yang tertahan pada bulan atau filter yang dipilih."
        />
      ) : (
        <div className="rounded-xl border border-neutral-200 bg-white shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <DataTable
            rows={tableRows}
            columns={columns}
            selectable={false}
            searchable={false}
            pageSize={Infinity}
            minWidth="1280px"
          />
        </div>
      )}

      {/* Selisih Definisi (Legacy vs Sistem) */}
      {selisihRows.length > 0 && (
        <div className="rounded-xl border border-neutral-200 bg-white p-4 shadow-xs dark:border-neutral-800 dark:bg-neutral-900">
          <div className="flex items-center gap-2">
            <Info className="size-4 text-primary-500" />
            <h2 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
              Laporan Perbedaan Definisi (Data Legacy)
            </h2>
          </div>
          <p className="mt-1 text-xs text-neutral-500">
            Perbandingan rumus sistem (DPP + PPN − PPh) dengan ledger lama ((Kwitansi + PPN) − PPh). Tidak mengubah angka tersimpan.
          </p>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-neutral-200 text-neutral-500 dark:border-neutral-800">
                <tr>
                  <th className="py-2 pr-3 font-medium">Promo</th>
                  <th className="py-2 pr-3 font-medium">Periode</th>
                  <th className="py-2 pr-3 text-right font-medium">Sistem</th>
                  <th className="py-2 pr-3 text-right font-medium">Ledger Lama</th>
                  <th className="py-2 pr-3 text-right font-medium">Selisih</th>
                  <th className="py-2 font-medium">Penjelasan</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100 dark:divide-neutral-800">
                {selisihRows.map((row) => (
                  <tr key={`${row.promo_id}-${row.periode}`}>
                    <td className="py-2 pr-3 font-mono font-semibold">{row.kode_promo}</td>
                    <td className="py-2 pr-3 font-mono">{row.periode}</td>
                    <td className="py-2 pr-3 text-right font-mono">{formatRupiah(row.hasil_sistem)}</td>
                    <td className="py-2 pr-3 text-right font-mono">{formatRupiah(row.hasil_ledger_lama)}</td>
                    <td className="py-2 pr-3 text-right font-mono font-semibold text-amber-600 dark:text-amber-400">
                      {formatRupiah(row.selisih)}
                    </td>
                    <td className="py-2 text-neutral-600 dark:text-neutral-400">{row.penjelasan}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Drill-down Sheet */}
      <Sheet
        open={Boolean(drilldownTarget)}
        onOpenChange={(open) => {
          if (!open) setDrilldownTarget(null);
        }}
      >
        <SheetContent side="right" className="max-w-xl">
          <SheetHeader>
            <SheetTitle>{drilldownTarget?.title ?? "Rincian Transaksi"}</SheetTitle>
            <SheetDescription>
              Daftar transaksi pembentuk nilai tertahan. Total baris cocok dengan angka ringkasan.
            </SheetDescription>
          </SheetHeader>
          <SheetBody>
            {drilldownQuery.isLoading ? (
              <p className="py-8 text-center text-xs text-neutral-500">Memuat rincian transaksi…</p>
            ) : drilldownQuery.isError ? (
              <ErrorState
                message={getApiErrorMessage(drilldownQuery.error, "Gagal memuat rincian.")}
                onRetry={() => void drilldownQuery.refetch()}
              />
            ) : (drilldownQuery.data?.data ?? []).length === 0 ? (
              <p className="py-8 text-center text-xs text-neutral-500">
                Belum ada transaksi untuk status ini pada periode terpilih.
              </p>
            ) : (
              <div className="space-y-3">
                <div className="flex items-center justify-between rounded-lg bg-neutral-50 px-3 py-2 text-xs dark:bg-neutral-900">
                  <span className="text-neutral-500">
                    Total ({drilldownQuery.data?.summary.count ?? 0} transaksi)
                  </span>
                  <span className="font-mono font-bold text-neutral-900 dark:text-neutral-100">
                    {formatRupiah(drilldownQuery.data?.summary.total_amount ?? 0)}
                  </span>
                </div>

                <div className="divide-y divide-neutral-100 rounded-lg border border-neutral-200 dark:divide-neutral-800 dark:border-neutral-800">
                  {(drilldownQuery.data?.data ?? []).map((item: AgingDetailRow) => (
                    <button
                      key={`${item.source}-${item.id}-${item.promo_id}-${item.periode}`}
                      type="button"
                      onClick={() => {
                        setDrilldownTarget(null);
                        navigate(detailRouteFor(item.ref.kind, item.ref.id));
                      }}
                      className="flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left transition hover:bg-neutral-50 dark:hover:bg-neutral-900"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="rounded bg-neutral-100 px-1.5 py-0.5 text-[10px] font-semibold text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
                            {SOURCE_LABELS[item.source]}
                          </span>
                          <span className="truncate font-mono text-xs font-semibold text-neutral-900 dark:text-neutral-100">
                            {item.identifier}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-neutral-500">
                          {item.kode_promo} · {item.date || item.periode}
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-neutral-900 dark:text-neutral-100">
                          {formatRupiah(item.amount)}
                        </span>
                        <ExternalLink className="size-3.5 text-neutral-400" />
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </SheetBody>
        </SheetContent>
      </Sheet>
    </div>
  );
}
