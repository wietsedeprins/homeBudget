import type { ReactNode } from "react";

import type { Category } from "@/lib/api";
import { formatAmount, formatMonth, shiftMonth } from "@/lib/money";

export function ErrorAlert({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p className="alert alert-error" role="alert">
      {message}
    </p>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}

/** Voortgangsbalk; ``percent`` is een decimale string ("80.5"), begrensd tot 100 in de weergave. */
export function ProgressBar({
  percent,
  tone = "ok",
  label,
}: {
  percent: string;
  tone?: "ok" | "warning" | "over";
  label: string;
}) {
  const width = Math.min(100, Math.max(0, Number.parseFloat(percent) || 0));
  return (
    <div
      className={`progress progress-${tone}`}
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(width)}
    >
      <span style={{ width: `${width}%` }} />
    </div>
  );
}

export function Amount({ value, currency = "EUR" }: { value: string; currency?: string }) {
  const negative = value.trim().startsWith("-");
  return (
    <span className={negative ? "amount amount-neg" : "amount amount-pos"}>
      {formatAmount(value, currency)}
    </span>
  );
}

export function CategoryLabel({ category }: { category: Category | undefined | null }) {
  if (!category) return <span className="muted">Zonder categorie</span>;
  return (
    <span className="category-label">
      <span className="swatch" style={{ background: category.color ?? "#9aa7b0" }} aria-hidden />
      {category.name}
    </span>
  );
}

/** Maandkiezer met vorige/volgende; ``month`` als "2026-12". */
export function MonthPicker({ month, onChange }: { month: string; onChange: (m: string) => void }) {
  return (
    <div className="month-picker">
      <button
        type="button"
        className="secondary"
        onClick={() => onChange(shiftMonth(month, -1))}
        aria-label="Vorige maand"
      >
        ‹
      </button>
      <strong aria-live="polite">{formatMonth(`${month}-01`)}</strong>
      <button
        type="button"
        className="secondary"
        onClick={() => onChange(shiftMonth(month, 1))}
        aria-label="Volgende maand"
      >
        ›
      </button>
    </div>
  );
}

export const KIND_LABELS: Record<Category["kind"], string> = {
  income: "Inkomsten",
  expense: "Uitgaven",
  transfer: "Overboeking",
};

/** Categorieën gegroepeerd per soort voor een <select>. */
export function CategoryOptions({ categories }: { categories: Category[] }) {
  return (
    <>
      {(["expense", "income", "transfer"] as const).map((kind) => (
        <optgroup key={kind} label={KIND_LABELS[kind]}>
          {categories
            .filter((c) => c.kind === kind)
            .sort((a, b) => a.name.localeCompare(b.name, "nl"))
            .map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
        </optgroup>
      ))}
    </>
  );
}
