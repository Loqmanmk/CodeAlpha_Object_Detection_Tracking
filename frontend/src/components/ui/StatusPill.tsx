import { LoaderCircle } from "lucide-react";

export type StatusTone = "idle" | "busy" | "live" | "done" | "error";

const DOT: Record<StatusTone, string> = {
  idle: "bg-ink-muted",
  busy: "",
  live: "bg-ok",
  done: "bg-ink",
  error: "bg-danger",
};

/** Status with a shape and a word, never colour alone. */
export function StatusPill({ tone, label }: { tone: StatusTone; label: string }) {
  return (
    <span
      role="status"
      className="inline-flex items-center gap-2 rounded-full border border-rule bg-surface px-3 py-1 text-sm text-ink"
    >
      {tone === "busy" ? (
        <LoaderCircle aria-hidden size={14} className="animate-spin text-ink-muted" />
      ) : (
        <span aria-hidden className={`size-2 rounded-full ${DOT[tone]}`} />
      )}
      {label}
    </span>
  );
}
