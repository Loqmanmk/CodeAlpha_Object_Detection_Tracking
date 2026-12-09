import { describe, expect, it } from "vitest";

import { endLabelOffsets } from "./chartLayout";

const point = (inCount: number, out: number) => ({ t: 0, in: inCount, out });

describe("endLabelOffsets", () => {
  it("lifts both labels above their lines when the lines are far apart", () => {
    const history = [point(0, 0), point(0, 2)];

    expect(endLabelOffsets(history.at(-1), history)).toEqual({ in: -6, out: -6 });
  });

  it("stacks the labels when the totals are equal (In on top)", () => {
    const history = [point(0, 0), point(3, 3)];

    expect(endLabelOffsets(history.at(-1), history)).toEqual({ in: -22, out: -6 });
  });

  it("stacks the higher series when the lines are only a few pixels apart", () => {
    const history = [point(0, 0), point(100, 101)];

    expect(endLabelOffsets(history.at(-1), history)).toEqual({ in: -6, out: -22 });
  });

  it("never puts a label below the axis on an empty chart", () => {
    const { in: inOffset, out } = endLabelOffsets(undefined, []);

    expect(inOffset).toBeLessThan(0);
    expect(out).toBeLessThan(0);
  });
});
