import type { LiveEvent, LiveStats, SessionInfo } from "../api/schemas";

export const SESSION_ID = "0123456789abcdef0123456789abcdef";

export function sessionFixture(overrides: Partial<SessionInfo> = {}): SessionInfo {
  const base = `/api/v1/sessions/${SESSION_ID}`;
  return {
    session_id: SESSION_ID,
    status: "starting",
    source_kind: "demo",
    created_at: "2026-12-09T10:00:00Z",
    message: null,
    links: { stream: `${base}/stream`, websocket: `${base}/ws`, events_csv: `${base}/events.csv` },
    ...overrides,
  };
}

export function statsFixture(
  counts: { in?: number; out?: number } = {},
  overrides: Partial<LiveStats> = {},
): LiveStats {
  return {
    type: "stats",
    status: "running",
    message: null,
    fps: 7.5,
    frames: 42,
    active_tracks: 2,
    unique_tracks: 5,
    position_s: 0,
    zones: [],
    counts: {
      in_total: counts.in ?? 0,
      out_total: counts.out ?? 0,
      in_by_class: {},
      out_by_class: {},
    },
    ...overrides,
  };
}

export function eventFixture(overrides: Partial<LiveEvent> = {}): LiveEvent {
  return {
    type: "event",
    event: "line_crossed",
    track_id: 12,
    class_name: "car",
    timestamp: 42.5,
    direction: "out",
    line_id: "main",
    ...overrides,
  };
}
