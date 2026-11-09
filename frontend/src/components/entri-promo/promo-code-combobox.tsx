import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { Check, Plus, Search } from "lucide-react";
import { Input } from "@/components/ui/form";
import { cn } from "@/lib/utils";
import { MASTER_PROMO_SEED } from "@/lib/promo";
import type { MasterPromo } from "@/types/promo";

interface PromoCodeComboboxProps {
  id?: string;
  value: string;
  onChange: (code: string, option?: MasterPromo) => void;
  error?: boolean;
  disabled?: boolean;
  allowCreate?: boolean;
  placeholder?: string;
  className?: string;
}

export function PromoCodeCombobox({
  id,
  value,
  onChange,
  error,
  disabled,
  allowCreate = false,
  placeholder = "Cari kode promo...",
  className,
}: PromoCodeComboboxProps) {
  const [query, setQuery] = useState(value);
  const [open, setOpen] = useState(false);
  const [highlighted, setHighlighted] = useState(-1);
  const containerRef = useRef<HTMLDivElement>(null);
  const listboxId = useId();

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

  const term = query.trim().toLowerCase();
  const filtered = useMemo(() => {
    const matches = term
      ? MASTER_PROMO_SEED.filter(
          (promo) =>
            promo.code.toLowerCase().includes(term) ||
            promo.criteria.toLowerCase().includes(term),
        )
      : MASTER_PROMO_SEED;

    return matches.slice(0, 6);
  }, [term]);

  const exactMatch = MASTER_PROMO_SEED.some(
    (promo) => promo.code.toLowerCase() === term,
  );
  const canCreate = allowCreate && term.length > 0 && !exactMatch;
  const optionCount = filtered.length + (canCreate ? 1 : 0);

  const selectOption = (option: MasterPromo) => {
    setQuery(option.code);
    onChange(option.code, option);
    setOpen(false);
    setHighlighted(-1);
  };

  const createCode = () => {
    if (!canCreate) {
      setOpen(true);
      return;
    }

    onChange(query.trim());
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
      setHighlighted((current) => (optionCount ? (current + 1) % optionCount : -1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setHighlighted((current) =>
        optionCount ? (current - 1 + optionCount) % optionCount : -1,
      );
    } else if (event.key === "Enter" && open) {
      if (highlighted >= 0 && highlighted < filtered.length) {
        event.preventDefault();
        selectOption(filtered[highlighted]);
      } else if (highlighted === filtered.length && canCreate) {
        event.preventDefault();
        createCode();
      }
    } else if (event.key === "Escape" && open) {
      event.preventDefault();
      event.stopPropagation();
      setOpen(false);
      setHighlighted(-1);
    }
  };

  return (
    <div ref={containerRef} className="relative">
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
        value={open ? query : value}
        error={error}
        disabled={disabled}
        placeholder={placeholder}
        className={className}
        leftIcon={<Search className="h-3.5 w-3.5" />}
        onFocus={() => {
          setQuery(value);
          setOpen(true);
        }}
        onKeyDown={handleKeyDown}
        onChange={(event) => {
          const nextValue = event.target.value;
          setQuery(nextValue);
          setOpen(true);
          setHighlighted(-1);
          onChange(nextValue);
        }}
      />

      {open && (
        <div className="absolute z-30 mt-1 w-full overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl">
          <div
            id={listboxId}
            role="listbox"
            className="max-h-64 overflow-y-auto p-1"
          >
            {filtered.map((promo, index) => (
              <button
                key={promo.code}
                type="button"
                role="option"
                aria-selected={highlighted === index}
                onMouseDown={(event) => event.preventDefault()}
                onMouseEnter={() => setHighlighted(index)}
                onClick={() => selectOption(promo)}
                className={cn(
                  "flex w-full items-start gap-2 rounded-lg px-2.5 py-2 text-left transition-colors",
                  highlighted === index ? "bg-slate-100" : "hover:bg-slate-50",
                )}
              >
                <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-400">
                  <Check className="h-3 w-3" />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-medium text-slate-800">
                    {promo.code}
                  </p>
                  <p className="truncate text-[11px] text-slate-500">
                    {promo.criteria} · {promo.promoType.replaceAll("_", " ")}
                  </p>
                </div>
              </button>
            ))}

            {filtered.length === 0 && (
              <p className="px-3 py-4 text-center text-xs text-slate-400">
                Tidak ada kode yang cocok di Master Promo.
              </p>
            )}

            {allowCreate && term.length > 0 && (
              <button
                type="button"
                role="option"
                aria-selected={highlighted === filtered.length}
                aria-disabled={exactMatch || !canCreate}
                onMouseDown={(event) => event.preventDefault()}
                onMouseEnter={() => setHighlighted(filtered.length)}
                onClick={createCode}
                className={cn(
                  "mt-1 flex w-full items-start gap-2 rounded-lg border border-dashed px-2.5 py-2 text-left transition-colors",
                  exactMatch
                    ? "cursor-not-allowed border-slate-200 opacity-60"
                    : "border-slate-300 hover:border-slate-400",
                  highlighted === filtered.length && !exactMatch
                    ? "bg-slate-100"
                    : "hover:bg-slate-50",
                )}
              >
                <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-slate-900 text-white">
                  <Plus className="h-3 w-3" />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-medium text-slate-800">
                    {exactMatch
                      ? `Kode “${query.trim()}” sudah terdaftar`
                      : term
                        ? `Buat kode baru “${query.trim()}”`
                        : "Buat kode baru"}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    {exactMatch
                      ? "Pilih kode yang ada untuk menghindari duplikasi."
                      : "Kode baru didaftarkan ke Master Promo saat entri disimpan."}
                  </p>
                </div>
              </button>
            )}
          </div>

          <div className="flex items-center justify-between border-t border-slate-100 px-3 py-2 text-[10px] text-slate-400">
            <span>{MASTER_PROMO_SEED.length} kode di Master Promo</span>
            <span>↑↓ pilih · Enter gunakan</span>
          </div>
        </div>
      )}
    </div>
  );
}
