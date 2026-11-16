export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl bg-ink-2 px-6 py-12 text-center" role="alert">
      <p className="text-sm text-ink-12">Data gagal dimuat</p>
      <p className="max-w-[52ch] text-sm text-ink-11">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-2 h-9 rounded-lg bg-panel px-4 text-sm text-ink-12 shadow-[var(--shadow-button)] focus-ring"
        >
          Coba lagi
        </button>
      )}
    </div>
  );
}
