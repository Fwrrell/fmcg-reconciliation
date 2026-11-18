import { useEffect, useRef } from "react";

const FOCUSABLE_SELECTOR = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  '[tabindex]:not([tabindex="-1"])',
].join(",");

/** Rendered controls only: a display:none field must not take the first Tab. */
function focusableIn(root: HTMLElement) {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (node) => node.getClientRects().length > 0,
  );
}

interface ModalFocusOptions {
  /**
   * Resolve the dialog element when the hook itself is not rendered inside it.
   * Needed for the shared SettleModal, which exposes no container ref.
   */
  selector?: string;
  /** SettleModal already closes on Escape; two handlers would double-fire. */
  escapeCloses?: boolean;
}

/**
 * Dialog keyboard contract: Tab stays inside, Escape closes, focus returns to
 * the trigger. Local to entri-promo because the shared settle-modal is outside
 * this task's write scope.
 */
export function useModalFocus<T extends HTMLElement = HTMLDivElement>(
  open: boolean,
  onClose: () => void,
  { selector, escapeCloses = true }: ModalFocusOptions = {},
) {
  const containerRef = useRef<T | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!open) return;

    const container =
      containerRef.current ??
      (selector ? document.querySelector<HTMLElement>(selector) : null);
    if (!container) return;

    const trigger =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    // Focus the first control rather than the panel, so the first Tab is predictable.
    (focusableIn(container)[0] ?? container).focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && escapeCloses) {
        event.stopPropagation();
        onCloseRef.current();
        return;
      }

      if (event.key !== "Tab") return;

      const items = focusableIn(container);
      if (items.length === 0) {
        event.preventDefault();
        container.focus();
        return;
      }

      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement;

      // Wrap at the edges, and pull focus back if it escaped the dialog.
      if (event.shiftKey && (active === first || !container.contains(active))) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (active === last || !container.contains(active))) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener("keydown", handleKeyDown, true);

    return () => {
      document.removeEventListener("keydown", handleKeyDown, true);
      document.body.style.overflow = previousOverflow;
      trigger?.focus();
    };
  }, [open, selector, escapeCloses]);

  return containerRef;
}
