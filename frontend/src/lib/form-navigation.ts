import type React from "react";

const IGNORED_INPUT_TYPES = new Set([
  "button",
  "submit",
  "reset",
  "file",
  "hidden",
]);

const FOCUSABLE_SELECTOR = [
  "input:not([disabled]):not([readonly])",
  "select:not([disabled])",
  "textarea:not([disabled]):not([readonly])",
  "button[aria-expanded]:not([disabled])",
].join(", ");

function isElementVisible(el: HTMLElement): boolean {
  if (el.tabIndex < 0) return false;
  if (el instanceof HTMLInputElement && el.type === "hidden") return false;
  return el.getClientRects().length > 0;
}

/**
 * Move focus to the next interactive form field when pressing Enter on
 * `<input>` or `<select>` instead of prematurely submitting the form.
 */
export function handleEnterKeyNavigation(
  event: React.KeyboardEvent<HTMLElement>,
): void {
  if (event.key !== "Enter") return;
  if (event.defaultPrevented || event.nativeEvent.isComposing) return;
  if (event.shiftKey || event.ctrlKey || event.altKey || event.metaKey) return;

  const target = event.target as HTMLElement | null;
  if (!target) return;

  if (target.isContentEditable) return;
  if (target.tagName === "TEXTAREA" || target.tagName === "BUTTON") return;

  // Let open SearchableSelect / listbox popovers consume Enter first.
  if (target.closest('[data-searchable-dropdown="true"], [role="listbox"]')) {
    return;
  }

  if (target.tagName !== "INPUT" && target.tagName !== "SELECT") return;
  if (
    target instanceof HTMLInputElement &&
    IGNORED_INPUT_TYPES.has(target.type.toLowerCase())
  ) {
    return;
  }

  const container = event.currentTarget;
  const focusables = Array.from(
    container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
  ).filter(
    (el) =>
      isElementVisible(el) &&
      !el.closest('[data-searchable-dropdown="true"]'),
  );

  const currentIndex = focusables.indexOf(target);
  if (currentIndex === -1) return;

  event.preventDefault();
  const nextEl = focusables[currentIndex + 1];
  if (nextEl) {
    nextEl.focus();
  }
}
