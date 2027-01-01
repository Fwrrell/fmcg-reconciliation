import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, Loader2, Save } from "lucide-react";
import { getDivision, updateDivision } from "@/services/admin";
import { RequiredMark } from "@/components/ui/form";
import { handleEnterKeyNavigation } from "@/lib/form-navigation";
import { BTN_GHOST, BTN_PRIMARY, FIELD, HELP, LABEL } from "@/pages/platform/platform-ui";

export function DivisionForm({ divisionId }: { divisionId: string }) {
  const navigate = useNavigate();
  const [code, setCode] = useState("");
  const [label, setLabel] = useState("");
  const [principal, setPrincipal] = useState("");
  const [active, setActive] = useState("true");
  const [ppnOverride, setPpnOverride] = useState("");
  const [effectivePpn, setEffectivePpn] = useState<number>(11);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    setLoading(true);
    void getDivision(divisionId)
      .then((data) => {
        if (!isMounted) return;
        setCode(data.code);
        setLabel(data.label);
        setPrincipal(data.principal || "");
        setActive(data.is_active ? "true" : "false");
        setPpnOverride(data.ppn_rate_override != null ? String(data.ppn_rate_override) : "");
        setEffectivePpn(data.effective_ppn_rate ?? 11);
      })
      .catch((err) => {
        if (!isMounted) return;
        setError(err instanceof Error ? err.message : "Gagal memuat data divisi.");
      })
      .finally(() => {
        if (isMounted) setLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [divisionId]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!label.trim()) {
      setError("Label divisi wajib diisi.");
      return;
    }

    const trimmedOverride = ppnOverride.trim();
    let parsedOverride: number | null = null;
    if (trimmedOverride !== "") {
      parsedOverride = Number(trimmedOverride);
      if (!Number.isFinite(parsedOverride) || parsedOverride < 0 || parsedOverride > 100) {
        setError("Override tarif PPN harus antara 0% dan 100%.");
        return;
      }
    }

    setSaving(true);
    setError(null);
    setSuccess(null);

    try {
      const res = await updateDivision(divisionId, {
        label: label.trim(),
        principal: principal.trim(),
        is_active: active === "true",
        ppn_rate_override: parsedOverride,
      });
      setEffectivePpn(res.data.effective_ppn_rate ?? 11);
      setSuccess("Data divisi berhasil diperbarui.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan perubahan divisi.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-8 text-xs text-neutral-500">
        <Loader2 className="size-4 animate-spin" />
        Memuat data divisi…
      </div>
    );
  }

  return (
    <form
      className="max-w-[460px]"
      onSubmit={handleSubmit}
      onKeyDown={handleEnterKeyNavigation}
    >
      {success && (
        <div
          role="alert"
          className="mb-4 flex items-center gap-2 rounded-lg bg-[var(--status-approved-tint)] px-3 py-2 text-xs text-[var(--status-approved-text)] border border-[var(--status-approved-edge)]"
        >
          <CheckCircle2 className="size-4 shrink-0" />
          {success}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-lg bg-[var(--status-rejected-tint)] px-3 py-2 text-xs text-[var(--status-rejected-text)] border border-[var(--status-rejected-edge)]"
        >
          {error}
        </div>
      )}

      <div className="flex flex-col gap-4">
        <div>
          <label htmlFor="division-code" className={LABEL}>
            Kode divisi
          </label>
          <input
            id="division-code"
            value={code}
            readOnly
            disabled
            title="Kode divisi tidak dapat diubah"
            className={`${FIELD} disabled:opacity-60 font-mono`}
          />
          <p className={HELP}>Kode dipakai di laporan dan sistem rekonsiliasi (read-only).</p>
        </div>

        <div>
          <label htmlFor="division-label" className={LABEL}>
            Label divisi
            <RequiredMark />
          </label>
          <input
            id="division-label"
            value={label}
            onChange={(event) => setLabel(event.target.value)}
            placeholder="contoh: Divisi A - Area Jakarta"
            required
            className={FIELD}
          />
        </div>

        <div>
          <label htmlFor="division-principal" className={LABEL}>
            Principal
          </label>
          <input
            id="division-principal"
            value={principal}
            onChange={(event) => setPrincipal(event.target.value)}
            placeholder="contoh: PT Sinar Distribusi"
            className={FIELD}
          />
          <p className={HELP}>Nama principal yang diwakili oleh divisi ini.</p>
        </div>

        <div>
          <label htmlFor="division-active" className={LABEL}>
            Status
          </label>
          <select
            id="division-active"
            value={active}
            onChange={(event) => setActive(event.target.value)}
            className={FIELD}
          >
            <option value="true">Aktif</option>
            <option value="false">Nonaktif</option>
          </select>
          <p className={HELP}>Divisi nonaktif tidak dapat dipilih oleh pengguna biasa.</p>
        </div>

        <div>
          <label htmlFor="division-ppn-override" className={LABEL}>
            Override Tarif PPN (%)
          </label>
          <input
            id="division-ppn-override"
            type="number"
            min="0"
            max="100"
            step="0.01"
            value={ppnOverride}
            onChange={(event) => setPpnOverride(event.target.value)}
            placeholder="Kosongkan untuk ikut tarif global"
            className={FIELD}
          />
          <p className={HELP}>
            Tarif PPN efektif saat ini: {effectivePpn}%. Kosongkan kolom ini agar divisi mengikuti tarif PPN global.
          </p>
        </div>
      </div>

      <div className="mt-6 flex items-center gap-2">
        <button type="submit" disabled={saving} className={BTN_PRIMARY}>
          {saving ? <Loader2 className="size-4 animate-spin" /> : <Save className="size-4" />}
          Simpan perubahan
        </button>
        <button
          type="button"
          onClick={() => navigate("/platform/divisi")}
          className={BTN_GHOST}
        >
          Kembali
        </button>
      </div>
    </form>
  );
}
