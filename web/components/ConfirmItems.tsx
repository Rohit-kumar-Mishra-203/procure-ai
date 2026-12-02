"use client";

import type { ExtractedItem } from "@/lib/api";

export type DraftItem = {
  key: number;
  name: string;
  quantity: string;
  unit: string;
  variety: string;
  category: string;
  missing: string[];
};

export const UNITS = ["kg", "g", "quintal", "ton", "l", "ml", "pcs", "dozen"];
export const CATEGORIES = [
  { value: "packed", label: "Packed / branded" },
  { value: "loose", label: "Loose (veg, grain)" },
  { value: "industrial", label: "Hardware / industrial" },
  { value: "other", label: "Other" },
];

const UNIT_ALIASES: Record<string, string> = {
  kgs: "kg", kilogram: "kg", kilograms: "kg",
  gm: "g", gram: "g", grams: "g",
  qtl: "quintal", tonne: "ton", mt: "ton",
  ltr: "l", litre: "l", liter: "l", litres: "l", liters: "l",
  pc: "pcs", piece: "pcs", pieces: "pcs", nos: "pcs", unit: "pcs", units: "pcs",
};

function normalizeUnit(u: string | null): string {
  const k = (u ?? "").trim().toLowerCase().replace(/\.$/, "");
  if (UNITS.includes(k)) return k;
  return UNIT_ALIASES[k] ?? "";
}

export function toDrafts(items: ExtractedItem[]): DraftItem[] {
  return items.map((it, i) => ({
    key: i,
    name: it.name,
    quantity: it.quantity != null ? String(it.quantity) : "",
    unit: normalizeUnit(it.unit),
    variety: it.variety_or_spec ?? "",
    category: it.category || "other",
    missing: it.missing_info ?? [],
  }));
}

export function draftProblem(d: DraftItem): string | null {
  if (!d.name.trim()) return "Every item needs a name";
  const q = Number(d.quantity);
  if (!d.quantity || !Number.isFinite(q) || q <= 0) return `Enter a quantity for "${d.name}"`;
  if (!d.unit) return `Choose a unit for "${d.name}"`;
  return null;
}

const field =
  "rounded-md border border-gray-300 bg-white px-2 py-1.5 text-sm text-gray-900";

export default function ConfirmItems({
  drafts,
  onChange,
  questions,
  assumptions,
  city,
  onCity,
  onBack,
  onConfirm,
  busy,
  error,
}: {
  drafts: DraftItem[];
  onChange: (d: DraftItem[]) => void;
  questions: string[];
  assumptions: string[];
  city: string;
  onCity: (c: string) => void;
  onBack: () => void;
  onConfirm: () => void;
  busy: boolean;
  error: string;
}) {
  const update = (key: number, patch: Partial<DraftItem>) =>
    onChange(drafts.map((d) => (d.key === key ? { ...d, ...patch } : d)));
  const remove = (key: number) => onChange(drafts.filter((d) => d.key !== key));
  const add = () =>
    onChange([
      ...drafts,
      {
        key: Math.max(-1, ...drafts.map((d) => d.key)) + 1,
        name: "",
        quantity: "",
        unit: "",
        variety: "",
        category: "other",
        missing: [],
      },
    ]);

  return (
    <div className="space-y-4 rounded-xl border border-gray-200 bg-white p-4 text-gray-900">
      <div>
        <h2 className="text-lg font-semibold">Check your items</h2>
        <p className="text-sm text-gray-500">
          Fix anything that is wrong. Adding the variety or size gives much better results.
        </p>
      </div>

      {questions.length > 0 && (
        <div className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">
          {questions.join(" · ")}
        </div>
      )}
      {assumptions.length > 0 && (
        <div className="rounded-md bg-gray-50 p-3 text-sm text-gray-700">
          Assumed: {assumptions.join(" · ")}
        </div>
      )}

      <div className="space-y-3">
        {drafts.map((d) => (
          <div key={d.key} className="rounded-lg border border-gray-200 p-3">
            <div className="grid gap-2 sm:grid-cols-12">
              <input
                aria-label="Item name"
                className={`${field} sm:col-span-4`}
                placeholder="Item name"
                maxLength={100}
                value={d.name}
                onChange={(e) => update(d.key, { name: e.target.value })}
              />
              <input
                aria-label="Quantity"
                className={`${field} sm:col-span-2`}
                placeholder="Qty"
                inputMode="decimal"
                value={d.quantity}
                onChange={(e) => update(d.key, { quantity: e.target.value })}
              />
              <select
                aria-label="Unit"
                className={`${field} sm:col-span-2`}
                value={d.unit}
                onChange={(e) => update(d.key, { unit: e.target.value })}
              >
                <option value="">Unit</option>
                {UNITS.map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </select>
              <select
                aria-label="Category"
                className={`${field} sm:col-span-3`}
                value={d.category}
                onChange={(e) => update(d.key, { category: e.target.value })}
              >
                {CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => remove(d.key)}
                aria-label="Remove item"
                className="rounded-md text-sm text-red-600 sm:col-span-1"
              >
                Remove
              </button>
            </div>
            <input
              aria-label="Variety or specification"
              className={`${field} mt-2 w-full`}
              placeholder="Variety / size / grade / brand (optional)"
              maxLength={100}
              value={d.variety}
              onChange={(e) => update(d.key, { variety: e.target.value })}
            />
            {d.missing.length > 0 && (
              <p className="mt-1 text-xs text-amber-700">
                Missing: {d.missing.join(", ")}
              </p>
            )}
          </div>
        ))}
      </div>

      <button type="button" onClick={add} className="text-sm underline">
        + Add another item
      </button>

      <div className="flex flex-wrap items-end gap-3 border-t border-gray-100 pt-4">
        <div>
          <label className="block text-sm font-medium">Delivery city</label>
          <input
            className={`${field} py-2`}
            minLength={2}
            maxLength={60}
            value={city}
            onChange={(e) => onCity(e.target.value)}
          />
        </div>
        <button
          type="button"
          onClick={onBack}
          className="rounded-md border border-gray-300 px-4 py-2 text-sm"
        >
          Back
        </button>
        <button
          type="button"
          disabled={busy || drafts.length === 0}
          onClick={onConfirm}
          className="rounded-md bg-black px-5 py-2 font-medium text-white disabled:opacity-50"
        >
          {busy ? "Starting..." : "Confirm and search"}
        </button>
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}
    </div>
  );
}