import { useEffect, useMemo, useState } from "react";
import { BarChart3, Building2, ClipboardList, FileSpreadsheet, FolderOpen, ScanLine, Settings, Users } from "lucide-react";
import { Sidebar, type SidebarSection } from "../../components/easyui/sidebar";
import { StatCard, StatGrid } from "../../components/easyui/stat-card";
import { DataTable, type DataTableColumn } from "../../components/easyui/data-table";
import { Badge } from "../../components/easyui/badge";
import { SettleModal } from "../../components/easyui/settle-modal";
import { Sheet, SheetBody, SheetClose, SheetContent, SheetFooter, SheetHeader, SheetTitle, SheetTrigger } from "../../components/easyui/sheet";
import { Skeleton, SkeletonAvatar, SkeletonText } from "../../components/easyui/skeleton";
import { Button } from "../../components/ui/button";

type Row = { id: number; kode: string; nama: string; jenis: string; nominal: number; status: "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED" };

const rupiah = (n: number) => `Rp ${n.toLocaleString("id-ID")}`;

const statusTone = { DRAFT: "neutral", SUBMITTED: "neutral", APPROVED: "success", REJECTED: "danger" } as const;

const columns: DataTableColumn<Row>[] = [
  { key: "kode", header: "Kode promo", width: "minmax(0, 1.2fr)", primary: true },
  { key: "nama", header: "Nama promo", width: "minmax(0, 2fr)" },
  { key: "jenis", header: "Jenis", width: "110px" },
  { key: "nominal", header: "Nominal", align: "right", width: "140px", cell: (r) => <span className="tabular">{rupiah(r.nominal)}</span> },
  {
    key: "status",
    header: "Status",
    width: "130px",
    cell: (r) => (
      <Badge tone={statusTone[r.status]} dot>
        {r.status}
      </Badge>
    ),
  },
];

const sections: SidebarSection[] = [
  {
    items: [
      { id: "dashboard", label: "Dasbor", icon: <BarChart3 className="size-4" /> },
      { id: "entri", label: "Entri Promo", icon: <ClipboardList className="size-4" />, badge: 6 },
      { id: "scan", label: "Pindai Dokumen", icon: <ScanLine className="size-4" /> },
    ],
  },
  {
    title: "Data",
    items: [
      { id: "monitoring", label: "Monitoring", icon: <FolderOpen className="size-4" /> },
      { id: "master", label: "Master Promo", icon: <FileSpreadsheet className="size-4" /> },
    ],
  },
  {
    title: "Administrasi",
    items: [
      { id: "tim", label: "Tim & Akses", icon: <Users className="size-4" /> },
      { id: "divisi", label: "Divisi", icon: <Building2 className="size-4" /> },
      { id: "pengaturan", label: "Pengaturan", icon: <Settings className="size-4" /> },
    ],
  },
];

const inkSteps = ["bg-ink-1", "bg-ink-2", "bg-ink-3", "bg-ink-4", "bg-ink-5", "bg-ink-6", "bg-ink-7", "bg-ink-8", "bg-ink-9", "bg-ink-10", "bg-ink-11", "bg-ink-12"];
const shadows = [
  { name: "shadow-button", className: "shadow-[var(--shadow-button)]" },
  { name: "shadow-card", className: "shadow-[var(--shadow-card)]" },
  { name: "shadow-modal", className: "shadow-[var(--shadow-modal)]" },
];
const statuses = [
  { name: "draft", className: "bg-[var(--status-draft-tint)] text-[var(--status-draft-text)]", dot: "bg-[var(--status-draft-solid)]" },
  { name: "submitted", className: "bg-[var(--status-submitted-tint)] text-[var(--status-submitted-text)]", dot: "bg-[var(--status-submitted-solid)]" },
  { name: "approved", className: "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]", dot: "bg-[var(--status-approved-solid)]" },
  { name: "rejected", className: "bg-[var(--status-rejected-tint)] text-[var(--status-rejected-text)]", dot: "bg-[var(--status-rejected-solid)]" },
  { name: "review", className: "bg-[var(--status-review-tint)] text-[var(--status-review-text)]", dot: "bg-[var(--status-review-solid)]" },
];

const Section = ({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) => (
  <section className="flex flex-col gap-3">
    <div>
      <h2 className="text-xl text-ink-12">{title}</h2>
      {note && <p className="mt-1 text-sm text-ink-11">{note}</p>}
    </div>
    {children}
  </section>
);

const Panel = ({ children, className = "" }: { children: React.ReactNode; className?: string }) => (
  <div className={`rounded-xl bg-panel p-4 shadow-[var(--shadow-card)] ${className}`}>{children}</div>
);

export default function UiPreviewPage() {
  const [dark, setDark] = useState(() => new URLSearchParams(window.location.search).get("theme") === "dark");
  const [active, setActive] = useState("entri");
  const [modalOpen, setModalOpen] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  const rows = useMemo<Row[]>(
    () => [
      { id: 1, kode: "FFI-1024", nama: "Promo Volume Oktober", jenis: "OFF INVOICE", nominal: 1250000, status: "DRAFT" },
      { id: 2, kode: "KINO-88", nama: "Program Display Q4", jenis: "ON INVOICE", nominal: 8400000, status: "SUBMITTED" },
      { id: 3, kode: "UFS-31", nama: "Retur Kemasan", jenis: "RETUR", nominal: 320000, status: "APPROVED" },
      { id: 4, kode: "GT-07", nama: "Cash Display", jenis: "CASH", nominal: 1750000, status: "REJECTED" },
    ],
    []
  );

  return (
    <div className="min-h-dvh bg-ground text-ink-12">
      <div className="mx-auto flex w-full max-w-[1200px] flex-col gap-8 px-5 py-8">
        <header className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-xs text-ink-10">Halaman uji komponen — data contoh, bukan data asli</p>
            <h1 className="mt-1 text-3xl tracking-[-0.02em]">Pondasi UI T1a</h1>
          </div>
          <Button variant="secondary" size="sm" onClick={() => setDark((v) => !v)}>
            {dark ? "Mode terang" : "Mode gelap"}
          </Button>
        </header>

        <Section title="Token netral" note="12 langkah ink; teks 9–12, garis 6–8, isian 1–5.">
          <div className="grid grid-cols-6 gap-2 sm:grid-cols-12">
            {inkSteps.map((step, index) => (
              <div key={step} className="flex flex-col gap-1">
                <div className={`h-10 rounded-md border border-line ${step}`} />
                <span className="text-xs text-ink-11">{index + 1}</span>
              </div>
            ))}
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <Panel className="bg-raised">
              <p className="text-xs text-ink-10">Panel</p>
              <p className="mt-1 text-sm text-ink-11">Permukaan kerja</p>
            </Panel>
            <Panel>
              <p className="text-xs text-ink-10">Raised</p>
              <p className="mt-1 text-sm text-ink-11">Kartu terangkat</p>
            </Panel>
            <div className="rounded-xl bg-ink-3 p-4">
              <p className="text-xs text-ink-11">Well</p>
              <p className="mt-1 text-sm text-ink-11">Kolom isian tenggelam</p>
            </div>
          </div>
        </Section>

        <Section title="Bayangan crisp" note="Ring 1px + drop tipis.">
          <div className="grid gap-3 sm:grid-cols-3">
            {shadows.map((shadow) => (
              <div key={shadow.name} className={`rounded-lg bg-panel p-3 text-sm text-ink-11 ${shadow.className}`}>
                <span className="text-ink-12">{shadow.name}</span>
              </div>
            ))}
          </div>
        </Section>

        <Section title="Skala tipe" note="Satu bobot; hierarki dari ukuran dan langkah ink.">
          <Panel className="flex flex-col gap-2">
            <p className="text-3xl tracking-[-0.02em] text-ink-12">Display 32/40</p>
            <p className="text-xl text-ink-12">Seksi 20/28</p>
            <p className="text-base text-ink-12">Judul kartu 16/24</p>
            <p className="text-sm text-ink-12">Body 13/20 — nilai</p>
            <p className="text-sm text-ink-11">Body 13/20 — deskripsi</p>
            <p className="text-xs text-ink-10">Meta 12/16 — 16 Nov 2026 22.45</p>
            <p className="tabular text-base text-ink-12">Rp 12.345.678</p>
          </Panel>
        </Section>

        <Section title="Peran status" note="Warna + teks; status tidak pernah warna saja.">
          <div className="grid gap-2 sm:grid-cols-5">
            {statuses.map((status) => (
              <div key={status.name} className={`flex items-center gap-2 rounded-lg p-3 ${status.className}`}>
                <span className={`size-2 rounded-full ${status.dot}`} />
                <span className="text-sm uppercase">{status.name}</span>
              </div>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="neutral" dot>Menunggu</Badge>
            <Badge tone="success" dot>Disetujui</Badge>
            <Badge tone="warning" dot>Perlu dicek</Badge>
            <Badge tone="danger" dot>Ditolak</Badge>
          </div>
        </Section>

        <Section title="Navigasi" note="Sidebar router-agnostic: activeId dari useLocation.">
          <div className="overflow-hidden rounded-xl bg-panel shadow-[var(--shadow-card)]">
            <div className="h-[420px]">
              <Sidebar
                sections={sections}
                activeId={active}
                onActiveChange={setActive}
                header={<span className="text-sm text-ink-12">SIAK Promo</span>}
                footer={<span className="text-xs text-ink-10">Divisi FFI · 16 Nov 2026</span>}
              />
            </div>
          </div>
        </Section>

        <Section title="Data" note="Kartu angka dan tabel bergaya tactile.">
          <StatGrid>
            <StatCard label="Entri bulan ini" value={128} trend={[40, 62, 55, 80, 96, 128]} previous={102} period="vs bulan lalu" />
            <StatCard label="Disetujui" value={94} trend={[20, 30, 48, 61, 80, 94]} previous={88} period="vs bulan lalu" />
            <StatCard label="Ditolak" value={7} trend={[4, 6, 5, 8, 6, 7]} previous={9} goodWhen="down" period="vs bulan lalu" />
          </StatGrid>
          <div className="rounded-xl bg-panel p-3 shadow-[var(--shadow-table)]">
            <DataTable rows={rows} columns={columns} searchable getRowLabel={(row) => row.kode} emptyState={<p className="text-sm text-ink-11">Belum ada entri.</p>} />
          </div>
        </Section>

        <Section title="Overlay" note="Modal dan sheet memakai bayangan crisp.">
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" onClick={() => setModalOpen(true)}>Buka modal</Button>
            <Sheet>
              <SheetTrigger className="inline-flex h-10 items-center rounded-lg bg-secondary px-4 text-sm text-ink-12">Buka sheet</SheetTrigger>
              <SheetContent side="right">
                <SheetHeader>
                  <SheetTitle>Filter monitoring</SheetTitle>
                </SheetHeader>
                <SheetBody>
                  <p className="text-sm text-ink-11">Panel samping di desktop, sheet di ponsel.</p>
                </SheetBody>
                <SheetFooter>
                  <SheetClose className="h-10 rounded-lg bg-primary px-4 text-sm text-primary-foreground">Tutup</SheetClose>
                </SheetFooter>
              </SheetContent>
            </Sheet>
          </div>
          <SettleModal
            open={modalOpen}
            onClose={() => setModalOpen(false)}
            title="Setujui 42 entri?"
            description="6 entri masih perlu dicek dan 2 gagal."
            footer={
              <>
                <Button variant="secondary" onClick={() => setModalOpen(false)}>Batal</Button>
                <Button variant="primary" onClick={() => setModalOpen(false)}>Setujui 42 entri</Button>
              </>
            }
          >
            <p className="text-sm text-ink-11">Entri yang sudah disetujui tidak bisa diubah.</p>
          </SettleModal>
        </Section>

        <Section title="Umpan balik" note="Skeleton dengan token yang sama.">
          <Panel className="flex flex-col gap-3">
            <SkeletonText lines={3} />
            <div className="flex items-center gap-2">
              <SkeletonAvatar size={36} />
              <Skeleton className="h-4 w-32 rounded-md" />
            </div>
          </Panel>
        </Section>
      </div>
    </div>
  );
}
