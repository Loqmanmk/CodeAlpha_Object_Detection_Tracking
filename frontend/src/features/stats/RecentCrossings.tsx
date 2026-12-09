import { Download } from "lucide-react";
import { useId } from "react";

import type { LiveEvent } from "../../api/schemas";
import { formatElapsed, sentenceCase } from "../../lib/format";

interface RecentCrossingsProps {
  events: LiveEvent[];
  csvUrl: string | null;
}

export function RecentCrossings({ events, csvUrl }: RecentCrossingsProps) {
  const titleId = useId();
  return (
    <section aria-labelledby={titleId}>
      <div className="mb-2 flex items-center justify-between gap-3">
        <h2 id={titleId} className="text-lg font-semibold text-ink">
          Recent crossings
        </h2>
        {csvUrl ? (
          <a
            href={csvUrl}
            download="crossings.csv"
            className="inline-flex min-h-9 items-center gap-2 rounded-md px-2 text-sm font-semibold text-ink hover:bg-sunken"
          >
            <Download aria-hidden size={16} />
            Download CSV
          </a>
        ) : (
          <span className="inline-flex min-h-9 items-center gap-2 px-2 text-sm text-ink-muted">
            <Download aria-hidden size={16} />
            Download CSV
          </span>
        )}
      </div>

      {events.length === 0 ? (
        <p className="rounded-md bg-sunken px-3 py-4 text-sm text-ink-muted">
          Each crossing shows up here with its time, newest first.
        </p>
      ) : (
        <ol className="max-h-64 divide-y divide-rule overflow-auto rounded-md border border-rule bg-surface">
          {events.map((event) => (
            <li
              key={`${event.track_id}-${event.direction ?? ""}-${event.timestamp}`}
              className="flex items-center gap-3 px-3 py-2 text-sm"
            >
              <span
                aria-hidden
                className={`h-4 w-1.5 shrink-0 rounded-full ${event.direction === "in" ? "bg-series-in" : "bg-series-out"}`}
              />
              <span className="min-w-0 flex-1 text-ink">
                {sentenceCase(event.class_name)}{" "}
                <span className="font-mono text-ink-muted">#{event.track_id}</span> went{" "}
                <span className="font-semibold">{event.direction ?? "across"}</span>
              </span>
              <span className="text-ink-muted tabular">{formatElapsed(event.timestamp)}</span>
            </li>
          ))}
        </ol>
      )}
      {csvUrl && (
        <p className="mt-2 text-xs text-ink-muted">
          The file lists every crossing in this session, not only these.
        </p>
      )}
    </section>
  );
}
