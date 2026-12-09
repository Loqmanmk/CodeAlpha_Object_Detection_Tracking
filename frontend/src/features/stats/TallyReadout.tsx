import type { LiveStats } from "../../api/schemas";
import { formatCount } from "../../lib/format";

interface TallyReadoutProps {
  stats: LiveStats | null;
  loading: boolean;
}

function Tally({
  label,
  value,
  keyClass,
  loading,
}: {
  label: string;
  value: number;
  keyClass: string;
  loading: boolean;
}) {
  return (
    <div className="min-w-0">
      <dt className="flex items-center gap-2 text-sm text-ink-muted">
        <span aria-hidden className={`h-3 w-1.5 rounded-full ${keyClass}`} />
        {label}
      </dt>
      <dd className="mt-1">
        {loading ? (
          <span aria-hidden className="block h-[3.75rem] w-24 skeleton rounded-sm" />
        ) : (
          // Remounting on change replays a short nudge so new counts catch the eye.
          <span
            key={value}
            className="block animate-tick text-tally font-bold tracking-tight text-ink tabular"
          >
            {formatCount(value)}
          </span>
        )}
      </dd>
    </div>
  );
}

/**
 * The tally: In and Out split by a yellow rule that mirrors the counting line
 * drawn on the video. This is the one loud element on the page.
 */
export function TallyReadout({ stats, loading }: TallyReadoutProps) {
  const counts = stats?.counts;
  return (
    <section aria-label="Counts" className="flex flex-wrap items-end gap-x-8 gap-y-4">
      <dl className="flex items-stretch gap-6 sm:gap-8">
        <Tally label="In" value={counts?.in_total ?? 0} keyClass="bg-series-in" loading={loading} />
        <div aria-hidden className="w-1 self-stretch rounded-full bg-signal" />
        <Tally
          label="Out"
          value={counts?.out_total ?? 0}
          keyClass="bg-series-out"
          loading={loading}
        />
      </dl>
      <dl className="flex gap-6 pb-1 text-sm sm:ml-auto">
        <div>
          <dt className="text-ink-muted">In view</dt>
          <dd className="text-xl font-semibold text-ink tabular">{stats?.active_tracks ?? 0}</dd>
        </div>
        <div>
          <dt className="text-ink-muted">Tracked so far</dt>
          <dd className="text-xl font-semibold text-ink tabular">{stats?.unique_tracks ?? 0}</dd>
        </div>
        <div>
          <dt className="text-ink-muted">Frames per second</dt>
          <dd className="text-xl font-semibold text-ink tabular">
            {stats ? stats.fps.toFixed(1) : "0.0"}
          </dd>
        </div>
      </dl>
    </section>
  );
}
