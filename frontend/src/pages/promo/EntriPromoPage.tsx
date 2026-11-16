import { useState } from "react";
import { Link } from "react-router-dom";
import { Files, PenLine, ScanLine } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { usePromoStore } from "@/store/usePromoStore";

const METHODS = [
  {
    title: "Scan AI (satu atau banyak dokumen)",
    description: "Unggah kwitansi PDF/gambar. AI mengisi draf, Anda mengurasi sebelum submit.",
    icon: <ScanLine className="size-4" />,
  },
  {
    title: "Bulk scan",
    description: "Unggah banyak file sekaligus; progres bisa ditinggal dan dilanjutkan.",
    icon: <Files className="size-4" />,
  },
  {
    title: "Input manual",
    description: "Isi field promo tanpa AI, untuk dokumen yang tidak terbaca.",
    icon: <PenLine className="size-4" />,
  },
];

export default function EntriPromoPage() {
  const openEntriPromoModal = usePromoStore((state) => state.openEntriPromoModal);
  const [opened, setOpened] = useState(false);

  const handleOpen = () => {
    openEntriPromoModal();
    setOpened(true);
  };

  return (
    <div>
      <PageHeader
        title="Entri Promo"
        description="Pilih cara memasukkan promo. Semua alur berakhir di kurasi sebelum disubmit."
        actions={
          <button
            type="button"
            onClick={handleOpen}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] transition-colors hover:bg-[var(--primary-hover)] focus-ring"
          >
            <ScanLine className="size-4" />
            Mulai entri
          </button>
        }
      />

      <div className="grid gap-3 sm:grid-cols-3">
        {METHODS.map((method) => (
          <button
            key={method.title}
            type="button"
            onClick={handleOpen}
            className="flex flex-col items-start gap-2 rounded-xl bg-panel p-4 text-left shadow-[var(--shadow-card)] transition-colors hover:bg-ink-2 focus-ring"
          >
            <span className="grid size-9 place-items-center rounded-lg bg-ink-3 text-ink-12">{method.icon}</span>
            <span className="text-sm text-ink-12">{method.title}</span>
            <span className="text-xs text-ink-11">{method.description}</span>
          </button>
        ))}
      </div>

      {opened && (
        <p className="mt-4 text-xs text-ink-11">
          Form entri terbuka sebagai dialog. Setelah submit, entri muncul di{" "}
          <Link to="/promo/monitoring" className="text-ink-12 underline underline-offset-4">
            Monitoring
          </Link>
          .
        </p>
      )}
    </div>
  );
}
