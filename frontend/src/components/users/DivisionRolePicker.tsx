import { useMemo, useState } from "react";
import { Plus, Search, Trash2, X } from "lucide-react";
import type { DivisionItem } from "@/services/admin";
import { ROLE_OPTIONS } from "@/lib/permissions";

export interface DivisionAssignment {
  division_id: string;
  role: "STAFF" | "ADMIN" | "SUPERADMIN";
}

export interface DivisionRolePickerProps {
  divisions: DivisionItem[];
  assignments: DivisionAssignment[];
  onChange: (assignments: DivisionAssignment[]) => void;
  defaultRole?: "STAFF" | "ADMIN" | "SUPERADMIN";
  disabled?: boolean;
}

export function DivisionRolePicker({
  divisions,
  assignments,
  onChange,
  defaultRole = "STAFF",
  disabled = false,
}: DivisionRolePickerProps) {
  const [search, setSearch] = useState("");
  const [dropdownOpen, setDropdownOpen] = useState(false);

  // Map division id to division object
  const divisionMap = useMemo(() => {
    const map = new Map<string, DivisionItem>();
    for (const d of divisions) {
      map.set(d.id, d);
    }
    return map;
  }, [divisions]);

  // Set of assigned division IDs
  const assignedIds = useMemo(
    () => new Set(assignments.map((a) => a.division_id)),
    [assignments]
  );

  // Available (unassigned) divisions matching search
  const availableDivisions = useMemo(() => {
    const q = search.trim().toLowerCase();
    return divisions.filter((d) => {
      if (assignedIds.has(d.id)) return false;
      if (!q) return true;
      return (
        d.code.toLowerCase().includes(q) ||
        d.label.toLowerCase().includes(q) ||
        (d.principal && d.principal.toLowerCase().includes(q))
      );
    });
  }, [divisions, assignedIds, search]);

  const handleAddDivision = (divisionId: string, roleToAssign = defaultRole) => {
    if (assignedIds.has(divisionId)) return;
    onChange([...assignments, { division_id: divisionId, role: roleToAssign }]);
    setSearch("");
    setDropdownOpen(false);
  };

  const handleRemoveDivision = (divisionId: string) => {
    onChange(assignments.filter((a) => a.division_id !== divisionId));
  };

  const handleRoleChange = (
    divisionId: string,
    role: "STAFF" | "ADMIN" | "SUPERADMIN"
  ) => {
    onChange(
      assignments.map((a) =>
        a.division_id === divisionId ? { ...a, role } : a
      )
    );
  };

  const handleSelectAll = () => {
    if (assignments.length === divisions.length) {
      onChange([]);
    } else {
      onChange(
        divisions.map((d) => {
          const existing = assignments.find((a) => a.division_id === d.id);
          return existing || { division_id: d.id, role: defaultRole };
        })
      );
    }
  };

  return (
    <div className="space-y-3">
      {/* Search Bar & Quick Add */}
      <div className="relative">
        <div className="flex items-center gap-2">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-neutral-400 dark:text-neutral-500" />
            <input
              type="text"
              value={search}
              disabled={disabled}
              onFocus={() => setDropdownOpen(true)}
              onChange={(e) => {
                setSearch(e.target.value);
                setDropdownOpen(true);
              }}
              placeholder="Cari divisi (misal: FFI, Horeca, ULI)..."
              className="h-9 w-full rounded-lg border border-neutral-200 bg-white pl-9 pr-3 text-xs text-neutral-900 placeholder:text-neutral-400 focus:border-neutral-900 focus:outline-none dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-100 dark:focus:border-neutral-100"
            />
            {search && (
              <button
                type="button"
                onClick={() => {
                  setSearch("");
                  setDropdownOpen(false);
                }}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-neutral-400 hover:text-neutral-600 dark:hover:text-neutral-200"
              >
                <X className="size-3.5" />
              </button>
            )}
          </div>

          <button
            type="button"
            disabled={disabled}
            onClick={handleSelectAll}
            className="h-9 shrink-0 rounded-lg border border-neutral-200 bg-neutral-50 px-3 text-xs font-medium text-neutral-700 hover:bg-neutral-100 hover:text-neutral-900 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-300 dark:hover:bg-neutral-800 cursor-pointer"
          >
            {assignments.length === divisions.length ? "Hapus Semua" : "Pilih Semua"}
          </button>
        </div>

        {/* Dropdown Suggestions */}
        {dropdownOpen && (
          <>
            <div
              className="fixed inset-0 z-20"
              onClick={() => setDropdownOpen(false)}
            />
            <div className="absolute left-0 right-0 top-full z-30 mt-1 max-h-48 overflow-y-auto rounded-lg border border-neutral-200 bg-white p-1 shadow-lg dark:border-neutral-800 dark:bg-neutral-900">
              {availableDivisions.length === 0 ? (
                <p className="p-3 text-center text-xs text-neutral-400">
                  {assignedIds.size === divisions.length
                    ? "Semua divisi telah ditugaskan."
                    : "Tidak ada divisi yang cocok."}
                </p>
              ) : (
                availableDivisions.map((div) => (
                  <button
                    key={div.id}
                    type="button"
                    onClick={() => handleAddDivision(div.id)}
                    className="flex w-full items-center justify-between rounded-md px-2.5 py-1.5 text-left text-xs hover:bg-neutral-100 dark:hover:bg-neutral-800"
                  >
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold text-neutral-900 dark:text-neutral-100">
                        {div.code}
                      </span>
                      <span className="text-neutral-600 dark:text-neutral-400">
                        {div.label}
                      </span>
                    </div>
                    <span className="inline-flex items-center gap-0.5 text-[11px] font-medium text-neutral-500">
                      <Plus className="size-3" /> Tambah
                    </span>
                  </button>
                ))
              )}
            </div>
          </>
        )}
      </div>

      {/* Quick Add Chips (Unassigned Divs) */}
      {availableDivisions.length > 0 && assignedIds.size < divisions.length && (
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
          <span className="text-[11px] text-neutral-400 mr-1">Rekomendasi:</span>
          {availableDivisions.slice(0, 5).map((div) => (
            <button
              key={div.id}
              type="button"
              disabled={disabled}
              onClick={() => handleAddDivision(div.id)}
              className="inline-flex items-center gap-1 rounded-md border border-dashed border-neutral-200 bg-white px-2 py-0.5 text-[11px] font-medium text-neutral-600 hover:border-neutral-400 hover:text-neutral-900 dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-400 dark:hover:border-neutral-600 dark:hover:text-neutral-200 cursor-pointer"
            >
              <Plus className="size-2.5" />
              {div.code}
            </button>
          ))}
        </div>
      )}

      {/* Assigned Divisions List */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between">
          <label className="text-[11px] font-semibold uppercase tracking-wider text-neutral-500">
            Divisi Ditugaskan ({assignments.length} dipilih)
          </label>
        </div>

        {assignments.length === 0 ? (
          <div className="rounded-lg border border-dashed border-neutral-200 p-4 text-center dark:border-neutral-800">
            <p className="text-xs text-neutral-500 dark:text-neutral-400">
              Belum ada divisi yang dipilih. Gunakan pencarian di atas untuk memilih penugasan divisi.
            </p>
          </div>
        ) : (
          <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1">
            {assignments.map((item) => {
              const div = divisionMap.get(item.division_id);
              if (!div) return null;
              return (
                <div
                  key={item.division_id}
                  className="flex items-center justify-between rounded-lg border border-neutral-200 bg-neutral-50/70 px-3 py-2 dark:border-neutral-800 dark:bg-neutral-900/50"
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="rounded bg-neutral-200 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-neutral-800 dark:bg-neutral-800 dark:text-neutral-200">
                      {div.code}
                    </span>
                    <span className="truncate text-xs font-medium text-neutral-900 dark:text-neutral-100">
                      {div.label}
                    </span>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <select
                      value={item.role}
                      disabled={disabled}
                      onChange={(e) =>
                        handleRoleChange(
                          item.division_id,
                          e.target.value as "STAFF" | "ADMIN" | "SUPERADMIN"
                        )
                      }
                      className="h-7 rounded border border-neutral-200 bg-white px-2 text-xs font-medium text-neutral-800 focus:outline-none dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-200"
                    >
                      {ROLE_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>

                    <button
                      type="button"
                      disabled={disabled}
                      onClick={() => handleRemoveDivision(item.division_id)}
                      className="rounded p-1 text-neutral-400 hover:bg-neutral-200 hover:text-red-600 dark:hover:bg-neutral-800 dark:hover:text-red-400 cursor-pointer"
                      title="Hapus penugasan divisi ini"
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
