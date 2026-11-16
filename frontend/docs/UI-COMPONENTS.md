# UI Components (T1a — catatan singkat)

Fondasi UI: token tactile di `src/index.css`, komponen EasyUI inti di `src/components/easyui/`.

## Pemasangan

- CLI dipin: `npx shadcn@4.23.0 add Surajmaurya1/easyui/<nama>`.
- `components.json`: `tailwind.config: ""` (Tailwind v4), `aliases.ui: "@/components/easyui"` → semua `add` menulis ke `src/components/easyui/`, tidak menimpa `src/components/ui/`.
- Dependency baru: **tidak ada** (cukup `framer-motion` + `lucide-react` yang sudah ada). Tanpa recharts/cmdk/Radix.
- `src/lib/utils.ts` + `src/lib/motion-tokens.ts` identik dengan punya repo; dua helper chart baru: `src/lib/chart-primitives.tsx`, `src/lib/dashboard-chart-utils.ts`.

## Komponen terpasang

| Komponen | Props inti |
|---|---|
| `Sidebar` | `sections`, `activeId`, `onActiveChange`, `header`, `footer`, `collapsed`, `mobileOpen` — router-agnostic |
| `DataTable` | `rows`, `columns`, `searchable`, `selectable`, `defaultSort`, `pageSize`, `emptyState`, `onRowClick`, `toolbar`; stacked card < 640px |
| `StatCard` / `StatGrid` | `label`, `value`, `trend`, `previous`/`delta`, `goodWhen`, `period`, `format`, `color` |
| `Badge` | `variant`, `tone` (neutral/success/warning/danger), `dot`, `pulse`, `onRemove` |
| `SettleModal` | `open`, `onClose`, `title`, `description`, `footer`, `closeOnBackdrop` |
| `Sheet` | `Sheet`, `SheetTrigger`, `SheetContent` (`side`), `SheetHeader/Title/Body/Footer`, `SheetClose` |
| `Skeleton` | `Skeleton`, `SkeletonText`, `SkeletonAvatar`, `SkeletonReveal` |

Migrasi pemakaian dari `src/components/ui/` (settle-modal, skeleton lama) ke versi `easyui/` menyusul saat layar dibangun; jangan dibiarkan dobel.

## Token yang tersedia

- Netral `--ink-1..12` (light + dark), `--root-ink-*`, alpha `--ink-a3/a4`.
- Surface: `--ground`, `--panel`, `--raised`, `--overlay`, `--line`, `--hairline`, `--focus-ring`.
- Bayangan crisp: `--shadow-button`, `--shadow-card`, `--shadow-modal` (plus table/menu/badge). Pakai `shadow-[var(--shadow-card)]`, jangan alias ke `@theme`.
- Radius: kontrol 6px, container 8px. Tipe: body 13/20, judul 16/24, seksi 20/28, display 32/40; satu bobot (500). Angka: class `tabular`.
- Status: `--status-{draft,submitted,approved,rejected,review}-{tint,edge,solid,text}`.
- Jembatan EasyUI (wajib agar komponen tidak no-op): `--surface`, `--surface-raised`, `--text-primary/secondary/muted/subtle`, `--border`, `--border-hover`, `--shadow-elevated` + utility `bg-surface`, `text-text-primary`, `border-border-hover`, dll.
- Dark token sudah ditulis (belum diverifikasi per layar).

## Halaman uji

```bash
cd frontend && npx vite
# http://localhost:5173/ui-preview.html  (?theme=dark untuk gelap)
```

Harness dev (`ui-preview.html` + `src/ui-preview.tsx`) menulis hasil cek token ke `#dev-errors` dan `data-tokens` di `<html>`; `vite build` tetap hanya memakai `index.html`. Screenshot: `docs/screenshots/ui-preview-{light,dark}.png`.

## Batasan

1. Komponen EasyUI masih membawa palette `neutral-*`/hex hardcoded — restyle ke token dilakukan saat layar yang memakainya dibangun.
2. `SettleModal` belum focus trap dan belum memindah fokus ke field pertama.
3. `Badge` tidak punya tone info; status SUBMITTED pakai token status langsung.
4. `StatCard` sparkline default ungu — kirim prop `color` bertoken.
