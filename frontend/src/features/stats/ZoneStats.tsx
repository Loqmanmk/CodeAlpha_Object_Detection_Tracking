import { useId } from "react";

import type { ZoneLive } from "../../api/schemas";
import { formatCount } from "../../lib/format";

/** "parking_lot" -> "Parking lot" */
function zoneName(id: string): string {
  const words = id.replace(/[_-]+/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function seconds(value: number): string {
  return `${value.toFixed(1)} s`;
}

/** Time spent in each zone; hidden when the server measures no zones. */
export function ZoneStats({ zones }: { zones: ZoneLive[] }) {
  const titleId = useId();
  if (zones.length === 0) return null;
  return (
    <section aria-labelledby={titleId}>
      <h2 id={titleId} className="mb-2 text-lg font-semibold text-ink">
        Time in zones
      </h2>
      <ul className="divide-y divide-rule rounded-md border border-rule bg-surface">
        {zones.map((zone) => (
          <li key={zone.zone_id} className="px-3 py-2">
            <p className="text-sm font-semibold text-ink">{zoneName(zone.zone_id)}</p>
            <dl className="mt-1 grid grid-cols-4 gap-2 text-xs">
              <div>
                <dt className="text-ink-muted">Inside now</dt>
                <dd className="text-base font-semibold text-ink tabular">
                  {formatCount(zone.inside)}
                </dd>
              </div>
              <div>
                <dt className="text-ink-muted">Visits</dt>
                <dd className="text-base font-semibold text-ink tabular">
                  {formatCount(zone.visits)}
                </dd>
              </div>
              <div>
                <dt className="text-ink-muted">Average</dt>
                <dd className="text-base font-semibold text-ink tabular">
                  {seconds(zone.avg_dwell_s)}
                </dd>
              </div>
              <div>
                <dt className="text-ink-muted">Longest</dt>
                <dd className="text-base font-semibold text-ink tabular">
                  {seconds(zone.max_dwell_s)}
                </dd>
              </div>
            </dl>
          </li>
        ))}
      </ul>
    </section>
  );
}
