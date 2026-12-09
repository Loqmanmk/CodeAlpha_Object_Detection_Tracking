/** Layout maths for the counts chart, kept separate so it can be unit-tested. */
import type { CountPoint } from "../session/sessionReducer";

export const CHART_HEIGHT = 224;
export const CHART_MARGIN = { top: 28, right: 64, bottom: 0, left: -16 } as const;
/** Approximate plot height: chart minus top margin and the x-axis band. */
const PLOT_HEIGHT = CHART_HEIGHT - CHART_MARGIN.top - 30;
const LABEL_GAP_PX = 16;
const LABEL_LIFT_PX = 6;

/**
 * Vertical offsets for the two end labels. Both sit above their line (never
 * on the x-axis); when the line ends are closer than a label's height, the
 * higher series (In on a tie) moves up one more row so they never overlap.
 */
export function endLabelOffsets(last: CountPoint | undefined, history: CountPoint[]) {
  if (!last) return { in: -LABEL_LIFT_PX, out: -LABEL_LIFT_PX };
  const domainMax = Math.max(2, ...history.map((p) => Math.max(p.in, p.out)));
  const gapPx = (Math.abs(last.in - last.out) * PLOT_HEIGHT) / domainMax;
  if (gapPx >= LABEL_GAP_PX) return { in: -LABEL_LIFT_PX, out: -LABEL_LIFT_PX };
  const stacked = -LABEL_LIFT_PX - LABEL_GAP_PX;
  return last.in >= last.out
    ? { in: stacked, out: -LABEL_LIFT_PX }
    : { in: -LABEL_LIFT_PX, out: stacked };
}
