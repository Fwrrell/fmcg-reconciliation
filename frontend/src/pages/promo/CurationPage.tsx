import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ErrorState } from "@/components/common/ErrorState";
import { CurationSplitView } from "@/components/entri-promo/curation-split-view";
import {
  fetchDocumentPreview,
  getApiErrorMessage,
  getIntakeJob,
  patchIntakeItem,
  submitAllIntake,
} from "@/services/promo";
import { draftFieldsPatch, draftMetaFromProvenance, formValuesFromDraft } from "@/lib/promo";
import type { IntakeJob, IntakeJobItem, PromoDraft, PromoFormValues, PromoSource } from "@/types/promo";
import { useAuthStore } from "@/store/useAuthStore";

function toDraft(item: IntakeJobItem): PromoDraft {
  return {
    ...formValuesFromDraft(item.draft),
    id: item.item_id,
    itemId: item.item_id,
    documentId: item.document_id,
    fileName: item.draft.no_dokumen ? `Dokumen ${item.draft.no_dokumen}` : `Dokumen ${item.seq}`,
    fileSize: 0,
    mimeType: "application/pdf",
    previewUrl: null,
    method: "scan",
    meta: draftMetaFromProvenance(item.provenance),
    serverStatus: item.status,
    submitted: item.status === "SUBMITTED",
    error: item.last_error,
  };
}

export default function CurationPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const navigate = useNavigate();
  const divisionId = useAuthStore((state) => state.activeDivisionId) ?? "";

  const [job, setJob] = useState<IntakeJob | null>(null);
  const [drafts, setDrafts] = useState<PromoDraft[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    if (!jobId) return;
    try {
      const result = await getIntakeJob(jobId);
      setJob(result);
      setDrafts(result.items.map(toDraft));
      setSelectedId((current) => current ?? result.items[0]?.item_id ?? null);
      setError(null);
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal memuat item kurasi."));
    }
  }, [jobId]);

  useEffect(() => {
    void load();
  }, [load]);

  const selected = useMemo(() => drafts.find((draft) => draft.itemId === selectedId) ?? null, [drafts, selectedId]);

  useEffect(() => {
    if (!selected?.documentId || selected.previewUrl) return;
    let cancelled = false;
    setPreviewLoading(true);
    fetchDocumentPreview(selected.documentId)
      .then((url) => {
        if (cancelled) return;
        setDrafts((current) => current.map((draft) => (draft.itemId === selected.itemId ? { ...draft, previewUrl: url } : draft)));
      })
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setPreviewLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selected?.documentId, selected?.itemId, selected?.previewUrl]);

  const handleChange = (patch: Partial<PromoFormValues>, source: PromoSource = "manual") => {
    if (!selectedId) return;
    setDrafts((current) =>
      current.map((draft) => {
        if (draft.itemId !== selectedId) return draft;
        const meta = { ...draft.meta };
        (Object.keys(patch) as Array<keyof PromoFormValues>).forEach((key) => {
          if (key in meta) meta[key as keyof PromoDraft["meta"]] = { source, confidence: null };
        });
        return { ...draft, ...patch, meta };
      })
    );
  };

  const handleSave = async () => {
    if (!selected) return;
    setSaving(true);
    try {
      await patchIntakeItem(selected.itemId, draftFieldsPatch(selected));
      setDrafts((current) => current.map((draft) => (draft.itemId === selected.itemId ? { ...draft, serverStatus: "EXTRACTED" } : draft)));
      setError(null);
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal menyimpan kurasi."));
    } finally {
      setSaving(false);
    }
  };

  const handleSubmitAll = async () => {
    if (!jobId) return;
    setSubmitting(true);
    try {
      await submitAllIntake(jobId);
      navigate("/promo/monitoring", { replace: true });
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal submit. Simpan kurasi setiap item lebih dulu."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Kurasi hasil scan"
        description="Periksa pratinjau kiri, koreksi field kanan, simpan tiap item sebelum submit semua."
        actions={
          <>
            <button
              type="button"
              onClick={() => void handleSave()}
              disabled={saving || !selected}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring disabled:opacity-60"
            >
              {saving && <Loader2 className="size-4 animate-spin" />}
              Simpan item
            </button>
            <button
              type="button"
              onClick={() => void handleSubmitAll()}
              disabled={submitting || !job}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground shadow-[var(--shadow-primary)] focus-ring disabled:opacity-60"
            >
              {submitting && <Loader2 className="size-4 animate-spin" />}
              Submit semua
            </button>
          </>
        }
      />

      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {drafts.length > 1 && (
        <div className="mb-4 flex flex-wrap gap-2">
          {drafts.map((draft) => (
            <button
              key={draft.itemId}
              type="button"
              onClick={() => setSelectedId(draft.itemId)}
              className={`inline-flex h-8 items-center gap-2 rounded-full px-3 text-xs transition-colors focus-ring ${
                draft.itemId === selectedId ? "bg-ink-12 text-ink-1" : "bg-panel text-ink-11 shadow-[var(--shadow-button)]"
              }`}
            >
              {draft.promoCode || `Item ${drafts.indexOf(draft) + 1}`}
              <StatusBadge status={draft.serverStatus} />
            </button>
          ))}
        </div>
      )}

      {selected ? (
        <CurationSplitView draft={selected} divisionId={divisionId} isPreviewLoading={previewLoading} onChange={handleChange} />
      ) : (
        <div className="rounded-xl bg-panel p-6 text-sm text-ink-11 shadow-[var(--shadow-card)]">Tidak ada item untuk dikurasi.</div>
      )}
    </div>
  );
}
