import { useId, useMemo, useState } from "react";
import {
  CartesianGrid,
  type LabelProps,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
  type TooltipValueType,
} from "recharts";

import { Button } from "../../components/ui/Button";
import { formatCount, formatElapsed } from "../../lib/format";
import type { CountPoint } from "../session/sessionReducer";
import { CHART_HEIGHT, CHART_MARGIN, endLabelOffsets } from "./chartLayout";

const SERIES = [
  { key: "in", label: "In", color: "var(--series-in)", swatch: "bg-series-in" },
  { key: "out", label: "Out", color: "var(--series-out)", swatch: "bg-series-out" },
] as const;

const AXIS_TICK = { fill: "var(--ink-muted)", fontSize: 12 };

function ChartTooltip({
  active,
  payload,
  label,
}: TooltipContentProps<TooltipValueType, string | number>) {
  if (!active || payload.length === 0) return null;
  return (
    <div className="rounded-md border border-rule bg-surface px-3 py-2 text-sm shadow-raised">
      <p className="font-semibold text-ink tabular">{formatElapsed(Number(label))}</p>
      {SERIES.map((series) => {
        const entry = payload.find((item) => item.dataKey === series.key);
        return (
          <p key={series.key} className="flex items-center gap-2 text-ink">
            <span aria-hidden className={`h-0.5 w-3 rounded-full ${series.swatch}`} />
            {series.label}
            <span className="ml-auto pl-4 font-semibold tabular">
              {formatCount(Number(entry?.value ?? 0))}
            </span>
          </p>
        );
      })}
    </div>
  );
}

/** Direct label at the end of each line: identity never relies on colour alone. */
function endLabel(name: string, lastIndex: number, dy: number) {
  function EndLabel(props: LabelProps & { index?: number }) {
    const { x, y, index, value } = props;
    if (index !== lastIndex || typeof x !== "number" || typeof y !== "number") return null;
    return (
      <text x={x + 6} y={y} dy={dy} fill="var(--ink)" fontSize={12} fontWeight={600}>
        {name} {formatCount(Number(value ?? 0))}
      </text>
    );
  }
  return EndLabel;
}

interface CountsChartProps {
  history: CountPoint[];
  hasSession: boolean;
}

export function CountsChart({ history, hasSession }: CountsChartProps) {
  const [asTable, setAsTable] = useState(false);
  const titleId = useId();
  const lastIndex = history.length - 1;
  const offsets = endLabelOffsets(history[lastIndex], history);

  // The table lists the moments counts changed, plus the latest sample.
  const tableRows = useMemo(
    () =>
      history.filter((point, i) => {
        const previous = history[i - 1];
        const changed = previous?.in !== point.in || previous.out !== point.out;
        return i === history.length - 1 || changed;
      }),
    [history],
  );

  const empty = !hasSession || history.length < 2;

  return (
    <section aria-labelledby={titleId}>
      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2">
        <h2 id={titleId} className="text-lg font-semibold text-ink">
          Crossings over time
        </h2>
        <ul className="flex gap-4 text-sm text-ink-muted" aria-label="Legend">
          {SERIES.map((series) => (
            <li key={series.key} className="flex items-center gap-2">
              <span aria-hidden className={`h-0.5 w-4 rounded-full ${series.swatch}`} />
              {series.label}
            </li>
          ))}
        </ul>
        <Button
          variant="ghost"
          className="ml-auto min-h-9 px-2 text-sm"
          aria-pressed={asTable}
          disabled={empty}
          onClick={() => {
            setAsTable((value) => !value);
          }}
        >
          {asTable ? "Show as chart" : "Show as table"}
        </Button>
      </div>

      {empty ? (
        <div className="flex h-56 items-center justify-center rounded-md bg-sunken px-6 text-center text-sm text-ink-muted">
          The running totals will draw here while a video plays.
        </div>
      ) : asTable ? (
        <div className="max-h-56 overflow-auto rounded-md border border-rule">
          <table className="w-full text-sm">
            <caption className="sr-only">Running totals at each change</caption>
            <thead className="sticky top-0 bg-surface text-left text-ink-muted">
              <tr>
                <th scope="col" className="px-3 py-2 font-semibold">
                  Time
                </th>
                <th scope="col" className="px-3 py-2 text-right font-semibold">
                  In
                </th>
                <th scope="col" className="px-3 py-2 text-right font-semibold">
                  Out
                </th>
              </tr>
            </thead>
            <tbody className="tabular">
              {tableRows.map((point) => (
                <tr key={point.t} className="border-t border-rule">
                  <td className="px-3 py-1.5">{formatElapsed(point.t)}</td>
                  <td className="px-3 py-1.5 text-right">{formatCount(point.in)}</td>
                  <td className="px-3 py-1.5 text-right">{formatCount(point.out)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div
          style={{ height: CHART_HEIGHT }}
          role="img"
          aria-label="Line chart of running in and out totals"
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={history} margin={CHART_MARGIN}>
              <CartesianGrid stroke="var(--rule)" strokeDasharray="2 4" vertical={false} />
              <XAxis
                dataKey="t"
                type="number"
                domain={[0, "dataMax"]}
                tickFormatter={formatElapsed}
                tick={AXIS_TICK}
                axisLine={{ stroke: "var(--rule)" }}
                tickLine={false}
                minTickGap={32}
              />
              <YAxis
                allowDecimals={false}
                domain={[0, (max: number) => Math.max(2, max)]}
                tick={AXIS_TICK}
                axisLine={false}
                tickLine={false}
                width={48}
              />
              <Tooltip
                content={ChartTooltip}
                cursor={{ stroke: "var(--ink-muted)", strokeWidth: 1 }}
                isAnimationActive={false}
              />
              {SERIES.map((series) => (
                <Line
                  key={series.key}
                  dataKey={series.key}
                  name={series.label}
                  type="stepAfter"
                  stroke={series.color}
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 4, stroke: "var(--surface)", strokeWidth: 2 }}
                  isAnimationActive={false}
                  label={endLabel(series.label, lastIndex, offsets[series.key])}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
