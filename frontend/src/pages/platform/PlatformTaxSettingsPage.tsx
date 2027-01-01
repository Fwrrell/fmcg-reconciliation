import { useCallback, useEffect, useMemo, useState } from "react";
import { CheckCircle2, Loader2, Pencil, Plus, RefreshCw, RotateCcw, Save, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { SettleModal } from "@/components/easyui/settle-modal";
import { Button } from "@/components/ui/button";
import { RequiredMark } from "@/components/ui/form";
import { handleEnterKeyNavigation } from "@/lib/form-navigation";
import { getApiErrorMessage } from "@/lib/errors";
import {
  createPphRate,
  deletePphRate,
  getAdminTaxSettings,
  listAdminPphRates,
  updateDivisionPpnOverride,
  updateGlobalPpnRate,
  updatePphRate,
  type AdminTaxSettings,
  type DivisionItem,
  type PphRateItem,
} from "@/services/admin";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  FIELD,
  HELP,
  LABEL,
  PlatformTable,
  type PlatformColumn,
} from "./platform-ui";

export default function PlatformTaxSettingsPage() {
  const [taxSettings, setTaxSettings] = useState<AdminTaxSettings | null>(null);
  const [pphRates, setPphRates] = useState<PphRateItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [globalPpnInput, setGlobalPpnInput] = useState("11");
  const [savingGlobal, setSavingGlobal] = useState(false);

  const [editingDiv, setEditingDiv] = useState<DivisionItem | null>(null);
  const [divOverrideInput, setDivOverrideInput] = useState("");
  const [savingDiv, setSavingDiv] = useState(false);

  const [pphModalOpen, setPphModalOpen] = useState(false);
  const [editingPph, setEditingPph] = useState<PphRateItem | null>(null);
  const [pphName, setPphName] = useState("");
  const [pphRateInput, setPphRateInput] = useState("0");
  const [pphSortOrder, setPphSortOrder] = useState("1");
  const [pphIsActive, setPphIsActive] = useState(true);
  const [pphIsDefault, setPphIsDefault] = useState(false);
  const [savingPph, setSavingPph] = useState(false);
  const [pphModalError, setPphModalError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [settingsRes, pphRes] = await Promise.all([
        getAdminTaxSettings(),
        listAdminPphRates(),
      ]);
      setTaxSettings(settingsRes);
      setGlobalPpnInput(String(settingsRes.global_ppn_rate));
      setPphRates(pphRes);
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal memuat pengaturan pajak."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleSaveGlobalPpn = async (e: React.FormEvent) => {
    e.preventDefault();
    const parsed = Number(globalPpnInput);
    if (!Number.isFinite(parsed) || parsed < 0 || parsed > 100) {
      setError("Tarif PPN global harus antara 0% dan 100%.");
      return;
    }

    setSavingGlobal(true);
    setError(null);
    setNotice(null);
    try {
      const res = await updateGlobalPpnRate(parsed);
      setNotice(`Tarif PPN global diperbarui menjadi ${res.data.global_ppn_rate}%.`);
      await loadData();
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal memperbarui tarif PPN global."));
    } finally {
      setSavingGlobal(false);
    }
  };

  const openDivOverrideModal = (div: DivisionItem) => {
    setEditingDiv(div);
    setDivOverrideInput(
      div.ppn_rate_override != null ? String(div.ppn_rate_override) : ""
    );
    setError(null);
    setNotice(null);
  };

  const handleSaveDivOverride = async (overrideVal: number | null) => {
    if (!editingDiv) return;
    setSavingDiv(true);
    setError(null);
    setNotice(null);
    try {
      await updateDivisionPpnOverride(editingDiv.id, overrideVal);
      setNotice(
        overrideVal == null
          ? `Divisi ${editingDiv.code} dikembalikan ke tarif PPN global.`
          : `Override PPN divisi ${editingDiv.code} diset menjadi ${overrideVal}%.`
      );
      setEditingDiv(null);
      await loadData();
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal memperbarui override PPN divisi."));
    } finally {
      setSavingDiv(false);
    }
  };

  const openCreatePph = () => {
    setEditingPph(null);
    setPphName("");
    setPphRateInput("0");
    setPphSortOrder(String(pphRates.length + 1));
    setPphIsActive(true);
    setPphIsDefault(false);
    setPphModalError(null);
    setPphModalOpen(true);
  };

  const openEditPph = (item: PphRateItem) => {
    setEditingPph(item);
    setPphName(item.name);
    setPphRateInput(String(item.rate));
    setPphSortOrder(String(item.sort_order));
    setPphIsActive(item.is_active);
    setPphIsDefault(item.is_default);
    setPphModalError(null);
    setPphModalOpen(true);
  };

  const handleSavePph = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const rateNum = Number(pphRateInput);
    const orderNum = Number(pphSortOrder);
    if (!pphName.trim()) {
      setPphModalError("Nama tarif PPh wajib diisi.");
      return;
    }
    if (!Number.isFinite(rateNum) || rateNum < 0 || rateNum > 100) {
      setPphModalError("Tarif PPh harus antara 0% dan 100%.");
      return;
    }
    if (!Number.isInteger(orderNum)) {
      setPphModalError("Urutan harus berupa bilangan bulat.");
      return;
    }

    setSavingPph(true);
    setPphModalError(null);
    setNotice(null);
    try {
      if (editingPph) {
        await updatePphRate(editingPph.id, {
          name: pphName.trim(),
          rate: rateNum,
          sort_order: orderNum,
          is_active: pphIsActive,
          is_default: pphIsDefault,
        });
        setNotice(`Tarif PPh "${pphName.trim()}" berhasil diperbarui.`);
      } else {
        await createPphRate({
          name: pphName.trim(),
          rate: rateNum,
          sort_order: orderNum,
          is_active: pphIsActive,
          is_default: pphIsDefault,
        });
        setNotice(`Tarif PPh "${pphName.trim()}" berhasil ditambahkan.`);
      }
      setPphModalOpen(false);
      await loadData();
    } catch (err) {
      setPphModalError(getApiErrorMessage(err, "Gagal menyimpan tarif PPh."));
    } finally {
      setSavingPph(false);
    }
  };

  const handleTogglePphActive = async (item: PphRateItem) => {
    setError(null);
    setNotice(null);
    try {
      await updatePphRate(item.id, { is_active: !item.is_active });
      setNotice(
        `Tarif PPh "${item.name}" ${!item.is_active ? "diaktifkan" : "dinonaktifkan"}.`
      );
      await loadData();
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal mengubah status tarif PPh."));
    }
  };

  const handleDeletePph = async (item: PphRateItem) => {
    if (!window.confirm(`Hapus tarif PPh "${item.name}"?`)) return;
    setError(null);
    setNotice(null);
    try {
      await deletePphRate(item.id);
      setNotice(`Tarif PPh "${item.name}" berhasil dihapus.`);
      await loadData();
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal menghapus tarif PPh."));
    }
  };

  const divisionColumns = useMemo<PlatformColumn<DivisionItem>[]>(
    () => [
      {
        key: "code",
        header: "Kode",
        cell: (row) => <span className="font-mono text-xs font-semibold">{row.code}</span>,
      },
      { key: "label", header: "Divisi", cell: (row) => row.label },
      {
        key: "ppn_rate_override",
        header: "Override PPN",
        numeric: true,
        cell: (row) =>
          row.ppn_rate_override != null ? (
            <span className="font-mono text-xs font-medium text-ink-12">
              {row.ppn_rate_override}%
            </span>
          ) : (
            <span className="text-xs text-ink-10">Ikut Global</span>
          ),
      },
      {
        key: "effective_ppn_rate",
        header: "PPN Efektif",
        numeric: true,
        cell: (row) => (
          <span className="font-mono text-xs font-semibold text-ink-12">
            {row.effective_ppn_rate ?? taxSettings?.global_ppn_rate ?? 11}%
          </span>
        ),
      },
      {
        key: "actions",
        header: "Aksi",
        cell: (row) => (
          <button
            type="button"
            onClick={() => openDivOverrideModal(row)}
            className="inline-flex items-center gap-1 rounded-lg border border-line bg-panel px-2.5 py-1 text-xs font-medium text-ink-12 hover:bg-ink-2 whitespace-nowrap cursor-pointer"
          >
            <Pencil className="size-3" />
            Atur PPN
          </button>
        ),
      },
    ],
    [taxSettings?.global_ppn_rate]
  );

  const pphColumns = useMemo<PlatformColumn<PphRateItem>[]>(
    () => [
      { key: "sort_order", header: "Urutan", numeric: true, cell: (row) => row.sort_order },
      {
        key: "name",
        header: "Nama Tarif PPh",
        cell: (row) => (
          <div className="flex items-center gap-2">
            <span className="font-medium text-ink-12">{row.name}</span>
            {row.is_default && (
              <span className="inline-flex rounded border border-line bg-ink-2 px-1.5 py-0.5 text-[10px] font-semibold text-ink-11">
                Default
              </span>
            )}
          </div>
        ),
      },
      {
        key: "rate",
        header: "Tarif (%)",
        numeric: true,
        cell: (row) => <span className="font-mono text-xs font-semibold">{row.rate}%</span>,
      },
      {
        key: "status",
        header: "Status",
        cell: (row) => (
          <span
            className={`inline-flex rounded px-2 py-0.5 text-xs font-medium ${
              row.is_active
                ? "bg-[var(--status-approved-tint)] text-[var(--status-approved-text)]"
                : "bg-ink-3 text-ink-10"
            }`}
          >
            {row.is_active ? "Aktif" : "Nonaktif"}
          </span>
        ),
      },
      {
        key: "actions",
        header: "Aksi",
        cell: (row) => (
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => openEditPph(row)}
              className="inline-flex items-center gap-1 rounded-lg border border-line bg-panel px-2.5 py-1 text-xs font-medium text-ink-12 hover:bg-ink-2 whitespace-nowrap cursor-pointer"
            >
              <Pencil className="size-3" />
              Edit
            </button>
            <button
              type="button"
              onClick={() => void handleTogglePphActive(row)}
              className="inline-flex items-center rounded-lg border border-line bg-panel px-2.5 py-1 text-xs font-medium text-ink-11 hover:bg-ink-2 whitespace-nowrap cursor-pointer"
            >
              {row.is_active ? "Nonaktifkan" : "Aktifkan"}
            </button>
            <button
              type="button"
              onClick={() => void handleDeletePph(row)}
              className="inline-flex items-center rounded-lg border border-line bg-panel px-2 py-1 text-xs text-[var(--status-rejected-text)] hover:bg-[var(--status-rejected-tint)] cursor-pointer"
              title="Hapus tarif PPh"
            >
              <Trash2 className="size-3.5" />
            </button>
          </div>
        ),
      },
    ],
    []
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Pengaturan Pajak"
        description="Kelola tarif PPN default global, override PPN per divisi, dan daftar tarif PPh untuk transaksi promo."
        actions={
          <button
            type="button"
            onClick={() => void loadData()}
            className={`${BTN_SECONDARY} whitespace-nowrap`}
            disabled={loading}
          >
            <RefreshCw className={`size-4 ${loading ? "animate-spin" : ""}`} />
            Muat ulang
          </button>
        }
      />

      {notice && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-[var(--status-approved-edge)] bg-[var(--status-approved-tint)] px-3.5 py-2.5 text-xs text-[var(--status-approved-text)]"
        >
          <CheckCircle2 className="size-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-[var(--status-rejected-edge)] bg-[var(--status-rejected-tint)] px-3.5 py-2.5 text-xs text-[var(--status-rejected-text)]"
        >
          {error}
        </div>
      )}

      {/* Global PPN Setting Card */}
      <section className="rounded-xl border border-line bg-panel p-5">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div className="max-w-xl">
            <h2 className="text-sm font-semibold text-ink-12">Tarif PPN Global Default</h2>
            <p className="mt-1 text-xs text-ink-10">
              Berlaku untuk seluruh divisi yang tidak memiliki override. Perubahan hanya memengaruhi transaksi baru karena setiap transaksi menyimpan snapshot tarif.
            </p>
          </div>

          <form onSubmit={handleSaveGlobalPpn} className="flex items-end gap-2">
            <div className="w-36">
              <label htmlFor="global-ppn-rate" className={LABEL}>
                Tarif PPN (%)
                <RequiredMark />
              </label>
              <input
                id="global-ppn-rate"
                type="number"
                min="0"
                max="100"
                step="0.01"
                value={globalPpnInput}
                onChange={(e) => setGlobalPpnInput(e.target.value)}
                className={FIELD}
                required
              />
            </div>
            <button
              type="submit"
              disabled={savingGlobal || loading}
              className={`${BTN_PRIMARY} whitespace-nowrap`}
            >
              {savingGlobal ? <Loader2 className="size-4 animate-spin" /> : <Save className="size-4" />}
              Simpan PPN Global
            </button>
          </form>
        </div>
      </section>

      {/* Master Dropdown PPh */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-ink-12">Master Tarif PPh (Dropdown)</h2>
            <p className="text-xs text-ink-10">
              Daftar tarif PPh aktif yang tampil sebagai pilihan dropdown pada Master Promo, Entri Promo, Staging Import, dan Approval.
            </p>
          </div>
          <button
            type="button"
            onClick={openCreatePph}
            className={`${BTN_PRIMARY} whitespace-nowrap`}
          >
            <Plus className="size-4" />
            Tambah Tarif PPh
          </button>
        </div>

        <PlatformTable
          columns={pphColumns}
          rowKey={(row) => row.id}
          state={
            loading
              ? { kind: "loading" }
              : { kind: "ready", rows: pphRates }
          }
        />
      </section>

      {/* Per-Division PPN Override */}
      <section className="space-y-3">
        <div>
          <h2 className="text-sm font-semibold text-ink-12">Override Tarif PPN per Divisi</h2>
          <p className="text-xs text-ink-10">
            Kosongkan override divisi agar mengikuti tarif PPN global ({taxSettings?.global_ppn_rate ?? 11}%).
          </p>
        </div>

        <PlatformTable
          columns={divisionColumns}
          rowKey={(row) => row.id}
          state={
            loading
              ? { kind: "loading" }
              : { kind: "ready", rows: taxSettings?.divisions ?? [] }
          }
        />
      </section>

      {/* Modal Override PPN Divisi */}
      <SettleModal
        open={Boolean(editingDiv)}
        onClose={() => {
          if (!savingDiv) setEditingDiv(null);
        }}
        size="sm"
        title={`Override PPN: ${editingDiv?.code ?? ""}`}
        description={editingDiv?.label ?? ""}
        footer={
          <div className="flex w-full items-center justify-between gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={savingDiv || editingDiv?.ppn_rate_override == null}
              onClick={() => void handleSaveDivOverride(null)}
              className="whitespace-nowrap"
            >
              <RotateCcw className="mr-1.5 size-3.5" />
              Ikut Global
            </Button>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={savingDiv}
                onClick={() => setEditingDiv(null)}
              >
                Batal
              </Button>
              <Button
                type="button"
                variant="default"
                size="sm"
                disabled={savingDiv}
                onClick={() => {
                  const trimmed = divOverrideInput.trim();
                  if (trimmed === "") {
                    void handleSaveDivOverride(null);
                    return;
                  }
                  const parsed = Number(trimmed);
                  if (!Number.isFinite(parsed) || parsed < 0 || parsed > 100) {
                    setError("Override PPN harus antara 0% dan 100%.");
                    return;
                  }
                  void handleSaveDivOverride(parsed);
                }}
              >
                {savingDiv ? <Loader2 className="mr-1.5 size-3.5 animate-spin" /> : null}
                Simpan
              </Button>
            </div>
          </div>
        }
      >
        <div className="space-y-3 py-1">
          <div>
            <label htmlFor="div-ppn-override" className={LABEL}>
              Tarif PPN Override (%)
            </label>
            <input
              id="div-ppn-override"
              type="number"
              min="0"
              max="100"
              step="0.01"
              value={divOverrideInput}
              onChange={(e) => setDivOverrideInput(e.target.value)}
              placeholder={`Kosongkan untuk ikut global (${taxSettings?.global_ppn_rate ?? 11}%)`}
              className={FIELD}
            />
            <p className={HELP}>
              Isi angka jika divisi ini memakai tarif khusus, atau kosongkan untuk kembali ke tarif global.
            </p>
          </div>
        </div>
      </SettleModal>

      {/* Modal Tambah / Edit PPh */}
      <SettleModal
        open={pphModalOpen}
        onClose={() => {
          if (!savingPph) setPphModalOpen(false);
        }}
        size="md"
        title={editingPph ? `Edit Tarif PPh: ${editingPph.name}` : "Tambah Tarif PPh"}
        description="Perubahan tarif tidak mengubah transaksi historis yang sudah tersimpan."
        footer={
          <div className="flex w-full items-center justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={savingPph}
              onClick={() => setPphModalOpen(false)}
            >
              Batal
            </Button>
            <Button
              type="button"
              variant="default"
              size="sm"
              disabled={savingPph}
              onClick={() => void handleSavePph()}
            >
              {savingPph ? <Loader2 className="mr-1.5 size-3.5 animate-spin" /> : null}
              Simpan
            </Button>
          </div>
        }
      >
        <form
          onSubmit={handleSavePph}
          onKeyDown={handleEnterKeyNavigation}
          className="space-y-4 py-1"
        >
          {pphModalError && (
            <div className="rounded-lg border border-[var(--status-rejected-edge)] bg-[var(--status-rejected-tint)] p-3 text-xs text-[var(--status-rejected-text)]">
              {pphModalError}
            </div>
          )}

          <div>
            <label htmlFor="pph-name" className={LABEL}>
              Nama Tarif PPh
              <RequiredMark />
            </label>
            <input
              id="pph-name"
              type="text"
              value={pphName}
              onChange={(e) => setPphName(e.target.value)}
              placeholder="cth: PPh 23 Jasa (2%)"
              className={FIELD}
              required
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="pph-rate" className={LABEL}>
                Tarif (%)
                <RequiredMark />
              </label>
              <input
                id="pph-rate"
                type="number"
                min="0"
                max="100"
                step="0.01"
                value={pphRateInput}
                onChange={(e) => setPphRateInput(e.target.value)}
                className={FIELD}
                required
              />
            </div>

            <div>
              <label htmlFor="pph-order" className={LABEL}>
                Urutan Tampil
              </label>
              <input
                id="pph-order"
                type="number"
                step="1"
                value={pphSortOrder}
                onChange={(e) => setPphSortOrder(e.target.value)}
                className={FIELD}
              />
            </div>
          </div>

          <div className="space-y-2 pt-1">
            <label className="flex items-center gap-2 text-xs text-ink-12 cursor-pointer">
              <input
                type="checkbox"
                checked={pphIsActive}
                onChange={(e) => setPphIsActive(e.target.checked)}
                className="size-4 rounded border-line"
              />
              <span>Aktif (tampilkan di dropdown form promo)</span>
            </label>

            <label className="flex items-center gap-2 text-xs text-ink-12 cursor-pointer">
              <input
                type="checkbox"
                checked={pphIsDefault}
                onChange={(e) => setPphIsDefault(e.target.checked)}
                className="size-4 rounded border-line"
              />
              <span>Jadikan pilihan default</span>
            </label>
          </div>
        </form>
      </SettleModal>
    </div>
  );
}
