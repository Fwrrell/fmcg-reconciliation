import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { Check, Loader2, Search } from "lucide-react";
import { Input } from "@/components/ui/form";
import { cn } from "@/lib/utils";
import { searchMasterPromos } from "@/services/promo";
import type { MasterPromo } from "@/types/promo";

interface PromoCodeComboboxProps {
  id?: string;
  divisionId: string;
  value: string;
  onChange: (code: string) => void;
  onSelect: (option: MasterPromo) => void;
  error?: boolean;
  disabled?: boolean;
  placeholder?: string;
  className?: string;
}

export function PromoCodeCombobox({
  id,
  divisionId,
  value,
  onChange,
  onSelect,
  error,
  disabled,
  placeholder = "Cari kode promo...",
  className,
}: PromoCodeComboboxProps) {
  const [query, setQuery] = useState(value);
  const [open, setOpen] = useState(false);
  const [options, setOptions] = useState<MasterPromo[]>([]);
  const [loading, setLoading] = useState(false);
  const [highlighted, setHighlighted] = useState(-1);
  const containerRef = useRef<HTMLDivElement>(null);
  const listboxId = useId();

  useEffect(() => {
    setQuery(value);
  }, [value]);

  useEffect(() => {
    if (!open) return;

    const handlePointerDown = (event: MouseEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    return () => document.removeEventListener("mousedown", handlePointerDown);
  }, [open]);

  useEffect(() => {
    if (!open || !divisionId) return;

    let cancelled = false;
    setLoading(true);

    const timer = window.setTimeout(async () => {
      try {
        const results = await searchMasterPromos(divisionId, query.trim(), {
          for_assign: true,
          assign_context: "entri",
        });
        if (!cancelled) setOptions(results);
      } catch {
        if (!cancelled) setOptions([]);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 300);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [open, query, divisionId]);

  const filtered = useMemo(() => options.slice(0, 8), [options]);
  const optionCount = filtered.length;

  const selectOption = (option: MasterPromo) => {
    setQuery(option.kode_promo);
    onSelect(option);
    setOpen(false);
    setHighlighted(-1);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (!open && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
      event.preventDefault();
      setOpen(true);
      return;
    }

    if (event.key === "ArrowDown") {
      event.preventDefault();
      setHighlighted((current) =>
        optionCount ? (current + 1) % optionCount : -1,
      );
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setHighlighted((current) =>
        optionCount ? (current - 1 + optionCount) % optionCount : -1,
      );
    } else if (event.key === "Enter" && open && highlighted >= 0) {
      event.preventDefault();
      selectOption(filtered[highlighted]);
    } else if (event.key === "Escape" && open) {
      event.preventDefault();
      event.stopPropagation();
      setOpen(false);
      setHighlighted(-1);
    }
  };

  return (
    <div
      ref={containerRef}
      className="relative"
      onBlur={(event) => {
        if (!containerRef.current?.contains(event.relatedTarget as Node | null)) {
          setOpen(false);
          setHighlighted(-1);
        }
      }}
    >
      <Input
        id={id}
        role="combobox"
        aria-expanded={open}
        aria-controls={listboxId}
        aria-autocomplete="list"
        aria-activedescendant={
          highlighted >= 0 ? `${listboxId}-option-${highlighted}` : undefined
        }
        autoComplete="off"
        value={query}
        error={error}
        disabled={disabled}
        placeholder={placeholder}
        className={className}
        leftIcon={<Search className="h-3.5 w-3.5" />}
        onFocus={() => setOpen(true)}
        onKeyDown={handleKeyDown}
        onChange={(event) => {
          const next = event.target.value;
          setQuery(next);
          setOpen(true);
          setHighlighted(-1);
          onChange(next);
        }}
      />

      {open && (
        <div className="absolute z-30 mt-1 w-full overflow-hidden rounded-xl border border-line bg-panel">
          <div
            id={listboxId}
            role="listbox"
            className="max-h-64 overflow-y-auto p-1"
          >
            {loading && (
              <p className="flex items-center gap-2 px-3 py-4 text-xs text-ink-10">
                <Loader2 className="h-3 w-3 animate-spin" />
                Mencari kode promo...
              </p>
            )}

            {!loading &&
              filtered.map((promo, index) => (
                <button
                  key={promo.id}
                  type="button"
                  role="option"
                  aria-selected={highlighted === index}
                  onMouseDown={(event) => event.preventDefault()}
                  onMouseEnter={() => setHighlighted(index)}
                  onClick={() => selectOption(promo)}
                  className={cn(
                    "flex w-full items-start gap-2 rounded-lg px-2.5 py-2 text-left transition-colors",
                    highlighted === index ? "bg-ink-3" : "hover:bg-ink-2",
                  )}
                >
                  <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-line bg-panel text-ink-10">
                    <Check className="h-3 w-3" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-medium text-ink-12">
                        {promo.kode_promo}
                      </p>
                      <span className="shrink-0 text-[10px] font-medium tabular-nums text-ink-10">
                        {promo.is_budget_locked && promo.budget_remaining != null
                          ? `Sisa Rp ${promo.budget_remaining.toLocaleString("id-ID")}`
                          : "Akumulasi Entri"}
                      </span>
                    </div>
                    <p className="truncate text-[11px] text-ink-11">
                      {promo.nama_promo} · {promo.jenis_promo.replaceAll("_", " ")} · Entri{" "}
                      {promo.entri_count ?? 0}/
                      {promo.max_entri == null ? "∞" : promo.max_entri}
                    </p>
                  </div>
                </button>
              ))}

            {!loading && filtered.length === 0 && (
              <p className="px-3 py-4 text-center text-xs text-ink-10">
                Belum ada program Multi-Entri yang cocok. Ketik kode promo langsung untuk membuat program baru.
              </p>
            )}
          </div>

          <div className="flex items-center justify-between border-t border-line px-3 py-2 text-[10px] text-ink-10">
            <span>Hanya program Multi-Entri aktif</span>
            <span>↑↓ pilih · Enter gunakan</span>
          </div>
        </div>
      )}
    </div>
  );
}
