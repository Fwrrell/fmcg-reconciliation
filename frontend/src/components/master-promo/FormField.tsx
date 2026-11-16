import type { ReactNode } from "react";

export function FormField({
  label,
  htmlFor,
  hint,
  error,
  children,
}: {
  label: string;
  htmlFor: string;
  hint?: string;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={htmlFor} className="text-xs text-ink-11">
        {label}
      </label>
      {children}
      {error ? (
        <p className="text-xs text-[var(--status-rejected-text)]">{error}</p>
      ) : hint ? (
        <p className="text-xs text-ink-10">{hint}</p>
      ) : null}
    </div>
  );
}
