import type { ReactNode } from "react";

export function EmptyState({ title, description, action }: { title: string; description?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl bg-ink-2 px-6 py-12 text-center">
      <p className="text-sm text-ink-12">{title}</p>
      {description && <p className="max-w-[52ch] text-sm text-ink-11">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
