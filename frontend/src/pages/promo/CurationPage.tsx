import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ErrorState } from "@/components/common/ErrorState";
import { CurationSplitView } from "@/components/entri-promo/curation-split-view";
import { ExistingPromoConfirmModal } from "@/components/entri-promo/ExistingPromoConfirmModal";
import {
  checkPromoCodesBeforeSubmit,
  fetchDocumentPreview,
  getApiErrorMessage,
  getIntakeItem,
  getIntakeJob,
  patchIntakeItem,
  submitAllIntake,
} from "@/services/promo";
import { draftFieldsPatch, draftMetaFromProvenance, formValuesFromDraft } from "@/lib/promo";
import type { IntakeJob, IntakeJobItem, MasterPromo, PromoDraft, PromoFormValues, PromoSource } from "@/types/promo";
import { useAuthStore } from "@/store/useAuthStore";

function toDraft(item: IntakeJobItem): PromoDraft {
  return {
    ...formValuesFromDraft(item.draft),
    id: item.item_id,
    itemId: item.item_id,
    documentId: item.document_id,
    // The job endpoint omits the original filename and file metadata; show the
    // document number until getIntakeItem resolves the real name, and never
    // claim a size or mime type the backend did not send.
    fileName: item.draft.no_dokumen ? `Dokumen ${item.draft.no_dokumen}` : `Item ${item.seq}`,
    fileSize: null,
    mimeType: null,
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
  // Submit feedback is not a failed load, so it must not render the retry block.
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [confirmPromos, setConfirmPromos] = useState<MasterPromo[]>([]);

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

  // Item detail carries the original filename; the job list does not.
  useEffect(() => {
    if (!selected?.itemId) return;
    let cancelled = false;
    getIntakeItem(selected.itemId)
      .then((detail) => {
        const name = detail.document?.original_name;
        if (cancelled || !name) return;
        setDrafts((current) =>
          current.map((draft) => (draft.itemId === selected.itemId ? { ...draft, fileName: name } : draft))
        );
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [selected?.itemId]);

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
    setAttempted(true);
    setNotice(null);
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

  const executeSubmitAll = async () => {
    if (!jobId) return;
    setConfirmPromos([]);
    setSubmitting(true);
    try {
      const result = await submitAllIntake(jobId);
      await load();
      // Nothing submitted means the items still need curation; navigating away
      // would look like success and lose the user's place.
      if (result.submitted === 0) {
        setNotice(
          result.skipped.length > 0
            ? `Belum ada entri yang disubmit: ${result.skipped[0].reason}`
            : "Belum ada entri yang siap disubmit. Lengkapi field wajib lalu simpan tiap item.",
        );
        return;
      }
      navigate("/promo/monitoring", { replace: true });
    } catch (err) {
      setError(getApiErrorMessage(err, "Gagal submit. Simpan kurasi setiap item lebih dulu."));
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmitAll = async () => {
    if (!jobId) return;
    setAttempted(true);
    setNotice(null);

    if (divisionId) {
      try {
        const readyCodes = drafts
          .filter((d) => !d.submitted && d.promoCode.trim())
          .map((d) => d.promoCode.trim());
        const summary = await checkPromoCodesBeforeSubmit(divisionId, readyCodes);
        if (summary.blockedReasons.length > 0) {
          setNotice(summary.blockedReasons[0]);
          return;
        }
        if (summary.existingPromos.length > 0) {
          setConfirmPromos(summary.existingPromos);
          return;
        }
      } catch {
        // Let backend enforce limits if precheck fails
      }
    }

    await executeSubmitAll();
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
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-panel px-4 text-sm text-ink-12 focus-ring disabled:opacity-60"
            >
              {saving && <Loader2 className="size-4 animate-spin" />}
              Simpan item
            </button>
            <button
              type="button"
              onClick={() => void handleSubmitAll()}
              disabled={submitting || !job}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground focus-ring disabled:opacity-60"
            >
              {submitting && <Loader2 className="size-4 animate-spin" />}
              Submit semua
            </button>
          </>
        }
      />

      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {notice && (
        <p role="status" className="mb-4 rounded-lg bg-[var(--status-review-tint)] px-3 py-2 text-xs text-[var(--status-review-text)]">
          {notice}
        </p>
      )}

      {drafts.length > 1 && (
        <div className="mb-4 flex flex-wrap gap-2">
          {drafts.map((draft) => (
            <button
              key={draft.itemId}
              type="button"
              onClick={() => setSelectedId(draft.itemId)}
              className={`inline-flex h-8 items-center gap-2 rounded-full px-3 text-xs transition-colors focus-ring ${
                draft.itemId === selectedId ? "bg-ink-12 text-ink-1" : "border border-line bg-panel text-ink-11"
              }`}
            >
              {draft.promoCode || `Item ${drafts.indexOf(draft) + 1}`}
              <StatusBadge status={draft.serverStatus} />
            </button>
          ))}
        </div>
      )}

      {selected ? (
        <CurationSplitView
          draft={selected}
          divisionId={divisionId}
          isPreviewLoading={previewLoading}
          onChange={handleChange}
          showErrors={attempted}
        />
      ) : (
        <div className="rounded-xl border border-line bg-panel p-6 text-sm text-ink-11">Tidak ada item untuk dikurasi.</div>
      )}

      <ExistingPromoConfirmModal
        open={confirmPromos.length > 0}
        promos={confirmPromos}
        submitting={submitting}
        onCancel={() => setConfirmPromos([])}
        onConfirm={() => void executeSubmitAll()}
      />
    </div>
  );
}
