import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";

/**
 * Recipes shared by every platform screen, so one control reads the same on all
 * twelve. A screen gets one primary action; everything else is secondary/ghost.
 */
export const BTN_PRIMARY =
  "inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm text-primary-foreground transition-colors hover:bg-[var(--primary-hover)] focus-ring disabled:opacity-60 disabled:hover:bg-primary";
export const BTN_SECONDARY =
  "inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-panel px-4 text-sm text-ink-12 transition-colors hover:bg-ink-2 focus-ring disabled:opacity-60";
export const BTN_GHOST =
  "inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm text-ink-11 transition-colors hover:bg-ink-3 hover:text-ink-12 focus-ring";

/** Fields are wells: ink-3 fill, no border; focus deepens the fill and rings for keyboard. */
export const FIELD =
  "h-9 w-full rounded-lg bg-ink-3 px-3 text-sm text-ink-12 outline-none transition-colors placeholder:text-ink-10 focus:bg-ink-4 focus-ring";
export const LABEL = "mb-1.5 block text-xs text-ink-10";
export const HELP = "mt-1 text-xs text-ink-10";

/**
 * An action whose endpoint does not exist yet. Disabled on purpose, and the
 * reason travels with it (tooltip, aria-label) instead of a dead grey button.
 */
export function PendingAction({
  label,
  icon: Icon,
  reason,
  primary = false,
}: {
  label: string;
  icon?: LucideIcon;
  reason: string;
  primary?: boolean;
}) {
  return (
    <span className="inline-flex cursor-not-allowed" title={reason}>
      <button
        type="button"
        disabled
        aria-disabled="true"
        aria-label={`${label} (${reason})`}
        className={primary ? BTN_PRIMARY : BTN_SECONDARY}
      >
        {Icon ? <Icon className="size-4" aria-hidden="true" /> : null}
        {label}
      </button>
    </span>
  );
}

/** The exact endpoint a screen is waiting for. Every UI-only screen ends with one. */
export function EndpointNote({ children }: { children: ReactNode }) {
  return <p className="mt-3 text-xs text-ink-10">{children}</p>;
}

export function EndpointCode({ children }: { children: ReactNode }) {
  return <span className="font-mono text-ink-11">{children}</span>;
}

export type PlatformColumn<T> = {
  key: string;
  header: string;
  /** Figures stay left-aligned with tabular digits, like every other platform table. */
  numeric?: boolean;
  cell: (row: T) => ReactNode;
};

/**
 * Four honest states: rows, loading skeleton, error with retry, or the pending
 * endpoint. The pending branch is the normal one while `/admin/*` is missing.
 */
export type PlatformTableState<T> =
  | { kind: "ready"; rows: T[] }
  | { kind: "loading" }
  | { kind: "error"; message: string; onRetry?: () => void }
  | { kind: "pending"; title: string; description: string; action?: ReactNode };

const CELL = "px-4 text-sm";

function SkeletonRows({ columnCount }: { columnCount: number }) {
  return (
    <>
      {[0, 1, 2].map((row) => (
        <tr key={row} className="h-[var(--row-h)] border-b-[0.5px] border-line last:border-0">
          {Array.from({ length: columnCount }, (_, cell) => (
            <td key={cell} className={CELL}>
              <span className="block h-3 w-24 animate-pulse rounded-sm bg-ink-4 motion-reduce:animate-none" />
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}

export function PlatformTable<T>({
  columns,
  state,
  rowKey,
  empty,
  /** Set inside an existing panel, so the table does not stack a second card on it. */
  flush = false,
  className,
}: {
  columns: PlatformColumn<T>[];
  state: PlatformTableState<T>;
  rowKey?: (row: T) => string;
  /** Shown when the endpoint answered with zero rows: what is missing, what to do. */
  empty?: ReactNode;
  flush?: boolean;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "overflow-hidden rounded-xl",
        flush ? "border-[0.5px] border-line" : "border border-line bg-panel",
        className
      )}
    >
      <table className="w-full text-left">
        <thead>
          <tr className="h-9 border-b-[0.5px] border-line bg-ink-2">
            {columns.map((column) => (
              <th key={column.key} scope="col" className={cn(CELL, "whitespace-nowrap text-xs text-ink-12")}>
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {state.kind === "loading" && <SkeletonRows columnCount={columns.length} />}

          {state.kind === "ready" &&
            state.rows.map((row, index) => (
              <tr
                key={rowKey ? rowKey(row) : index}
                className="h-[var(--row-h)] border-b-[0.5px] border-line transition-colors last:border-0 hover:bg-ink-2"
              >
                {columns.map((column, cellIndex) => (
                  <td
                    key={column.key}
                    className={cn(
                      CELL,
                      "text-ink-11",
                      cellIndex === 0 && "text-ink-12",
                      column.numeric && "tabular"
                    )}
                  >
                    {column.cell(row)}
                  </td>
                ))}
              </tr>
            ))}

          {state.kind === "ready" && state.rows.length === 0 && empty && (
            <tr>
              <td colSpan={columns.length} className="p-3">
                {empty}
              </td>
            </tr>
          )}

          {state.kind === "error" && (
            <tr>
              <td colSpan={columns.length} className="p-3">
                <ErrorState message={state.message} onRetry={state.onRetry} />
              </td>
            </tr>
          )}

          {state.kind === "pending" && (
            <tr>
              <td colSpan={columns.length} className="p-3">
                <EmptyState title={state.title} description={state.description} action={state.action} />
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

/** Loading placeholder for panels that are not tables (status card, forms). */
export function PanelSkeleton({ lines = 2 }: { lines?: number }) {
  return (
    <div className="space-y-2" aria-hidden="true">
      {Array.from({ length: lines }, (_, line) => (
        <div
          key={line}
          className={cn(
            "h-3 animate-pulse rounded-sm bg-ink-4 motion-reduce:animate-none",
            line === lines - 1 ? "w-1/2" : "w-full"
          )}
        />
      ))}
    </div>
  );
}
