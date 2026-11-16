export const inputClass =
  "h-9 w-full rounded-lg bg-ink-3 px-3 text-sm text-ink-12 outline-none placeholder:text-ink-10 focus:ring-2 focus:ring-[var(--focus-ring)] disabled:opacity-60";

export const selectClass = inputClass;

export const PROMO_TYPE_LABEL: Record<string, string> = {
  OFF_INVOICE: "Off invoice",
  ON_INVOICE: "On invoice",
  CASH: "Cash",
  RETUR: "Retur",
  REMOVAL: "Removal",
};
