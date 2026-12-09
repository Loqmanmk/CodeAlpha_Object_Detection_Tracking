import { describe, expect, it } from "vitest";

import { eventFixture, sessionFixture, statsFixture } from "../../test/fixtures";
import {
  initialSessionState,
  MAX_EVENTS,
  sessionReducer,
  type SessionAction,
  type SessionState,
} from "./sessionReducer";

function run(actions: SessionAction[], state: SessionState = initialSessionState) {
  return actions.reduce(sessionReducer, state);
}

const T0 = 1_000_000;

describe("sessionReducer", () => {
  it("goes from upload to running", () => {
    const state = run([
      { type: "upload_started" },
      { type: "upload_progress", fraction: 0.5 },
      { type: "starting" },
      { type: "session_created", session: sessionFixture(), now: T0 },
      { type: "stats", stats: statsFixture({ in: 1 }), now: T0 + 500 },
    ]);

    expect(state.phase).toBe("running");
    expect(state.uploadProgress).toBe(1);
    expect(state.stats?.counts.in_total).toBe(1);
  });

  it("clamps upload progress", () => {
    expect(run([{ type: "upload_progress", fraction: 3 }]).uploadProgress).toBe(1);
  });

  it("samples history once a second of video unless counts change", () => {
    const created = run([{ type: "session_created", session: sessionFixture(), now: T0 }]);
    const at = (position_s: number, counts = {}) => statsFixture(counts, { position_s });
    const state = run(
      [
        { type: "stats", stats: at(0.4), now: T0 + 400 },
        { type: "stats", stats: at(1.2), now: T0 + 5000 }, // wall clock is irrelevant
        { type: "stats", stats: at(1.5, { out: 1 }), now: T0 + 9000 },
      ],
      created,
    );

    expect(state.history).toEqual([
      { t: 0, in: 0, out: 0 },
      { t: 1.2, in: 0, out: 0 },
      { t: 1.5, in: 0, out: 1 },
    ]);
  });

  it("keeps the newest crossings first and caps the list", () => {
    const actions: SessionAction[] = Array.from({ length: MAX_EVENTS + 5 }, (_, i) => ({
      type: "event",
      event: eventFixture({ track_id: i }),
    }));

    const state = run(actions);

    expect(state.events).toHaveLength(MAX_EVENTS);
    expect(state.events[0]?.track_id).toBe(MAX_EVENTS + 4);
  });

  it("ignores non-crossing events", () => {
    const state = run([{ type: "event", event: eventFixture({ event: "zone_entered" }) }]);

    expect(state.events).toEqual([]);
  });

  it("surfaces a server failure message", () => {
    const state = run([
      { type: "session_created", session: sessionFixture(), now: T0 },
      {
        type: "stats",
        stats: statsFixture({}, { status: "failed", message: "Could not open the stream." }),
        now: T0 + 500,
      },
    ]);

    expect(state.phase).toBe("failed");
    expect(state.error).toBe("Could not open the stream.");
  });

  it("ignores late stats after the user stopped", () => {
    const stopped = run([
      { type: "session_created", session: sessionFixture(), now: T0 },
      { type: "stopped" },
    ]);

    const state = sessionReducer(stopped, {
      type: "stats",
      stats: statsFixture({ in: 9 }),
      now: T0 + 500,
    });

    expect(state).toBe(stopped);
  });

  it("starts a new session clean after a stopped one", () => {
    const previous = run([
      { type: "session_created", session: sessionFixture(), now: T0 },
      { type: "stats", stats: statsFixture({ out: 2 }), now: T0 + 500 },
      { type: "event", event: eventFixture() },
      { type: "stopped" },
      { type: "csv_saved", url: "blob:previous-session" },
    ]);

    const next = sessionReducer(previous, { type: "starting" });

    expect(next.phase).toBe("starting");
    expect(next.savedCsvUrl).toBeNull();
    expect(next.events).toEqual([]);
    expect(next.stats).toBeNull();
    expect(next.session).toBeNull();
  });

  it("finishes when the video ends", () => {
    const state = run([
      { type: "session_created", session: sessionFixture(), now: T0 },
      { type: "stats", stats: statsFixture({ in: 3 }, { status: "finished" }), now: T0 + 500 },
    ]);

    expect(state.phase).toBe("finished");
    expect(state.error).toBeNull();
  });
});
