import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, ChevronDown, Search, X } from "lucide-react";

export interface SearchableSelectOption {
  value: string;
  label: string;
  sublabel?: string;
  keywords?: string;
  disabled?: boolean;
}

export interface SearchableSelectProps {
  options: SearchableSelectOption[];
  value: string;
  onChange: (value: string) => void;
  onSearchChange?: (query: string) => void;
  filterLocally?: boolean;
  placeholder?: string;
  searchPlaceholder?: string;
  emptyText?: string;
  allowEmpty?: boolean;
  emptyLabel?: string;
  disabled?: boolean;
  className?: string;
  "aria-label"?: string;
}

export function SearchableSelect({
  options,
  value,
  onChange,
  onSearchChange,
  filterLocally = true,
  placeholder = "Pilih item...",
  searchPlaceholder = "Cari kode atau nama...",
  emptyText = "Tidak ada data yang cocok.",
  allowEmpty = false,
  emptyLabel = "Semua",
  disabled = false,
  className = "",
  "aria-label": ariaLabel,
}: SearchableSelectProps) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const onSearchChangeRef = useRef(onSearchChange);

  useEffect(() => {
    onSearchChangeRef.current = onSearchChange;
  });

  const closeDropdown = useCallback(() => {
    setOpen(false);
    setSearch("");
    onSearchChangeRef.current?.("");
  }, []);

  const selectedOption = useMemo(
    () => options.find((opt) => opt.value === value) ?? null,
    [options, value],
  );

  const filteredOptions = useMemo(() => {
    if (!filterLocally) return options;
    const q = search.trim().toLowerCase();
    if (!q) return options;
    return options.filter((opt) => {
      const haystack = `${opt.label} ${opt.sublabel ?? ""} ${opt.keywords ?? ""}`.toLowerCase();
      return haystack.includes(q);
    });
  }, [filterLocally, options, search]);

  useEffect(() => {
    if (!open) return;
    const timer = setTimeout(() => {
      inputRef.current?.focus();
    }, 10);

    const handleOutside = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        closeDropdown();
      }
    };
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        closeDropdown();
      }
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, [open, closeDropdown]);

  return (
    <div ref={containerRef} className={`relative w-full ${className}`}>
      <button
        type="button"
        disabled={disabled}
        aria-label={ariaLabel}
        aria-expanded={open}
        onClick={() => {
          if (disabled) return;
          if (open) closeDropdown();
          else setOpen(true);
        }}
        className="flex h-9 w-full items-center justify-between gap-2 rounded-lg border border-neutral-200 bg-white px-3 text-left text-xs text-neutral-800 transition hover:border-neutral-300 focus:border-primary-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100"
      >
        <span className={`truncate ${selectedOption ? "" : "text-neutral-400 dark:text-neutral-500"}`}>
          {selectedOption
            ? selectedOption.label
            : allowEmpty && value === ""
              ? emptyLabel
              : placeholder}
        </span>
        <div className="flex shrink-0 items-center gap-1 text-neutral-400">
          {allowEmpty && value !== "" && !disabled && (
            <span
              role="button"
              tabIndex={-1}
              aria-label="Hapus pilihan"
              onClick={(e) => {
                e.stopPropagation();
                onChange("");
                closeDropdown();
              }}
              className="rounded p-0.5 hover:bg-neutral-100 hover:text-neutral-700 dark:hover:bg-neutral-800 dark:hover:text-neutral-200"
            >
              <X className="size-3.5" />
            </span>
          )}
          <ChevronDown className={`size-4 transition-transform ${open ? "rotate-180" : ""}`} />
        </div>
      </button>

      {open && (
        <div
          data-searchable-dropdown="true"
          className="absolute left-0 top-full z-50 mt-1 w-full min-w-[240px] rounded-xl border border-neutral-200 bg-white dark:border-neutral-700 dark:bg-neutral-900"
        >
          <div className="border-b border-neutral-100 p-2 dark:border-neutral-800">
            <div className="relative flex items-center">
              <Search className="pointer-events-none absolute left-2.5 size-3.5 text-neutral-400" />
              <input
                ref={inputRef}
                type="text"
                value={search}
                onChange={(e) => {
                  const nextValue = e.target.value;
                  setSearch(nextValue);
                  onSearchChange?.(nextValue);
                }}
                placeholder={searchPlaceholder}
                className="h-8 w-full rounded-lg border border-neutral-200 bg-neutral-50 pl-8 pr-2.5 text-xs text-neutral-800 placeholder:text-neutral-400 focus:border-primary-500 focus:bg-white focus:outline-none dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-100"
              />
            </div>
          </div>

          <div className="max-h-60 overflow-y-auto p-1">
            {allowEmpty && !search.trim() && (
              <button
                type="button"
                onClick={() => {
                  onChange("");
                  closeDropdown();
                }}
                className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs transition hover:bg-neutral-100 dark:hover:bg-neutral-800 ${
                  value === "" ? "bg-primary-50 font-medium text-primary-700 dark:bg-primary-950/40 dark:text-primary-300" : "text-neutral-600 dark:text-neutral-300"
                }`}
              >
                <span className="truncate">{emptyLabel}</span>
                {value === "" && <Check className="size-3.5 shrink-0" />}
              </button>
            )}

            {filteredOptions.length === 0 ? (
              <div className="px-3 py-4 text-center text-xs text-neutral-400">
                {emptyText}
              </div>
            ) : (
              filteredOptions.map((opt) => {
                const isSelected = opt.value === value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    disabled={opt.disabled}
                    onClick={() => {
                      if (opt.disabled) return;
                      onChange(opt.value);
                      closeDropdown();
                    }}
                    className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition disabled:cursor-not-allowed disabled:opacity-50 ${
                      isSelected
                        ? "bg-primary-50 font-medium text-primary-700 dark:bg-primary-950/40 dark:text-primary-300"
                        : "text-neutral-700 hover:bg-neutral-100 dark:text-neutral-200 dark:hover:bg-neutral-800"
                    }`}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="truncate">{opt.label}</div>
                      {opt.sublabel && (
                        <div className="truncate text-[11px] text-neutral-500 dark:text-neutral-400">
                          {opt.sublabel}
                        </div>
                      )}
                    </div>
                    {isSelected && <Check className="size-3.5 shrink-0 text-primary-600" />}
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
