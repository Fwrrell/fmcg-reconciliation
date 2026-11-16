import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { EmptyState } from "@/components/common/EmptyState";

export default function JobHistoryPage() {
  const navigate = useNavigate();
  const [jobId, setJobId] = useState("");

  return (
    <div>
      <PageHeader
        title="Riwayat scan"
        description="Daftar job scan AI dan statusnya. Daftar job belum tersedia dari backend; detail job tunggal sudah bisa dibuka."
      />

      <div className="mb-4 flex flex-wrap items-end gap-2 rounded-xl bg-panel p-4 shadow-[var(--shadow-card)]">
        <div className="flex flex-col gap-1">
          <label htmlFor="job-id" className="text-xs text-ink-11">
            Buka job berdasarkan ID
          </label>
          <input
            id="job-id"
            value={jobId}
            onChange={(event) => setJobId(event.target.value)}
            placeholder="Tempel ID job scan"
            className="h-9 w-72 rounded-lg bg-ink-3 px-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)]"
          />
        </div>
        <button
          type="button"
          disabled={jobId.trim().length < 8}
          onClick={() => navigate(`/promo/scan/${jobId.trim()}`)}
          className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring disabled:opacity-60"
        >
          Buka progres
          <ArrowRight className="size-4" />
        </button>
      </div>

      <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-table)]">
        <table className="w-full text-left text-sm">
          <thead className="bg-ink-2 text-xs text-ink-10">
            <tr>
              {["Dibuat", "Job ID", "Jumlah dokumen", "Status", "Aksi"].map((column) => (
                <th key={column} className="whitespace-nowrap px-4 py-2.5 font-normal">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
        </table>
        <EmptyState
          title="Riwayat job belum tersedia"
          description="Endpoint daftar job (GET /promo/intake/jobs) belum ada. Selama menunggu, buka job lewat ID dari halaman scan atau dari respons upload."
        />
      </div>

      <p className="mt-3 text-xs text-ink-10">Menunggu API backend: GET /promo/intake/jobs?division_id=…&amp;page=…</p>
    </div>
  );
}
