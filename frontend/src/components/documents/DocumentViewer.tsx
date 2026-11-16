import { useCallback, useEffect, useRef, useState } from "react";
import { AxiosError } from "axios";
import { Loader2, Minus, Plus, RotateCcw } from "lucide-react";
import { fetchDocumentPreview } from "@/services/promo";
import { getApiErrorMessage } from "@/lib/errors";

const MIN_ZOOM = 0.5;
const MAX_ZOOM = 4;

export function DocumentViewer({ documentId, fileName }: { documentId: string; fileName?: string | null }) {
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const dragging = useRef<{ x: number; y: number } | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchDocumentPreview(documentId)
      .then((objectUrl) => {
        if (!cancelled) setUrl(objectUrl);
      })
      .catch((err) => {
        if (cancelled) return;
        const status = err instanceof AxiosError ? err.response?.status : undefined;
        if (status === 404) {
          setError("Server tidak bisa merender pratinjau dokumen ini. Unduh dokumen asli atau buka file dari penyimpanan divisi.");
          return;
        }
        setError(getApiErrorMessage(err, "Pratinjau dokumen gagal dimuat."));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [documentId]);

  const reset = useCallback(() => {
    setZoom(1);
    setOffset({ x: 0, y: 0 });
  }, []);

  return (
    <div className="rounded-xl bg-panel shadow-[var(--shadow-card)]">
      <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5">
        <p className="truncate text-sm text-ink-12">{fileName ?? "Pratinjau dokumen"}</p>
        <div className="flex items-center gap-1">
          <button
            type="button"
            aria-label="Perkecil"
            onClick={() => setZoom((value) => Math.max(MIN_ZOOM, Number((value - 0.25).toFixed(2))))}
            className="inline-flex size-8 items-center justify-center rounded-lg text-ink-11 transition-colors hover:bg-ink-3 hover:text-ink-12 focus-ring"
          >
            <Minus className="size-4" />
          </button>
          <span className="tabular w-12 text-center text-xs text-ink-11">{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            aria-label="Perbesar"
            onClick={() => setZoom((value) => Math.min(MAX_ZOOM, Number((value + 0.25).toFixed(2))))}
            className="inline-flex size-8 items-center justify-center rounded-lg text-ink-11 transition-colors hover:bg-ink-3 hover:text-ink-12 focus-ring"
          >
            <Plus className="size-4" />
          </button>
          <button
            type="button"
            aria-label="Kembalikan tampilan"
            onClick={reset}
            className="inline-flex size-8 items-center justify-center rounded-lg text-ink-11 transition-colors hover:bg-ink-3 hover:text-ink-12 focus-ring"
          >
            <RotateCcw className="size-4" />
          </button>
        </div>
      </div>

      <div
        className="relative h-[560px] overflow-hidden bg-ink-2"
        onPointerDown={(event) => {
          dragging.current = { x: event.clientX - offset.x, y: event.clientY - offset.y };
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={(event) => {
          if (!dragging.current) return;
          setOffset({ x: event.clientX - dragging.current.x, y: event.clientY - dragging.current.y });
        }}
        onPointerUp={() => {
          dragging.current = null;
        }}
        onPointerCancel={() => {
          dragging.current = null;
        }}
      >
        {loading ? (
          <div className="flex h-full items-center justify-center gap-2 text-sm text-ink-11">
            <Loader2 className="size-4 animate-spin" />
            Memuat pratinjau…
          </div>
        ) : error ? (
          <div className="flex h-full flex-col items-center justify-center gap-1 px-6 text-center" role="alert">
            <p className="text-sm text-ink-12">Pratinjau tidak tersedia</p>
            <p className="text-sm text-ink-11">{error}</p>
          </div>
        ) : url ? (
          <img
            src={url}
            alt={`Pratinjau ${fileName ?? documentId}`}
            draggable={false}
            className="absolute left-1/2 top-1/2 max-h-none cursor-grab select-none active:cursor-grabbing"
            style={{
              transform: `translate(calc(-50% + ${offset.x}px), calc(-50% + ${offset.y}px)) scale(${zoom})`,
              transformOrigin: "center",
            }}
          />
        ) : null}
      </div>

      <p className="border-t border-line px-4 py-2 text-xs text-ink-10">
        Tarik gambar untuk menggeser, gunakan tombol + / − untuk zoom. Hanya halaman pertama yang dirender backend.
      </p>
    </div>
  );
}
