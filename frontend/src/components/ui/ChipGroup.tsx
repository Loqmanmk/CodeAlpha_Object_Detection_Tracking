import { Check } from "lucide-react";
import { useId } from "react";

interface ChipGroupProps {
  legend: string;
  hint?: string;
  error?: string | null;
  options: readonly { id: string; label: string }[];
  selected: readonly string[];
  onChange: (selected: string[]) => void;
  disabled?: boolean;
}

/** A group of checkboxes styled as toggle chips. */
export function ChipGroup({
  legend,
  hint,
  error,
  options,
  selected,
  onChange,
  disabled = false,
}: ChipGroupProps) {
  const hintId = useId();
  const errorId = useId();
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(" ");

  return (
    <fieldset disabled={disabled} aria-describedby={describedBy || undefined} className="min-w-0">
      <legend className="mb-2 text-sm font-semibold text-ink">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((option) => {
          const checked = selected.includes(option.id);
          return (
            <label
              key={option.id}
              className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-full border border-rule bg-surface px-3 text-sm text-ink transition-colors duration-(--duration-fast) hover:bg-sunken has-checked:border-ink has-checked:bg-ink has-checked:text-canvas has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-focus has-disabled:cursor-not-allowed has-disabled:opacity-60"
            >
              <input
                type="checkbox"
                className="sr-only"
                checked={checked}
                onChange={() => {
                  onChange(
                    checked ? selected.filter((id) => id !== option.id) : [...selected, option.id],
                  );
                }}
              />
              {checked && <Check aria-hidden size={14} strokeWidth={3} />}
              {option.label}
            </label>
          );
        })}
      </div>
      {hint && (
        <p id={hintId} className="mt-2 text-xs text-ink-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className="mt-2 text-sm text-danger">
          {error}
        </p>
      )}
    </fieldset>
  );
}
