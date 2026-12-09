/**
 * Pure state machine for one counting session.
 *
 * idle -> (uploading) -> starting -> running -> finished | failed | stopped
 *
 * Kept free of React and I/O so every transition is unit-tested.
 */
import type { LiveEvent, LiveStats, SessionInfo } from "../../api/schemas";
import type { ConnectionState } from "../../api/socket";

export type Phase =
  "idle" | "uploading" | "starting" | "running" | "finished" | "failed" | "stopped";

/** One sample of cumulative counts, `t` seconds after the session started. */
export interface CountPoint {
  t: number;
  in: number;
  out: number;
}

export interface SessionState {
  phase: Phase;
  session: SessionInfo | null;
  stats: LiveStats | null;
  events: LiveEvent[];
  history: CountPoint[];
  connection: ConnectionState;
  uploadProgress: number;
  error: string | null;
  startedAt: number | null;
  /** Local copy of the events CSV, kept after the server session is deleted. */
  savedCsvUrl: string | null;
}

export type SessionAction =
  | { type: "reset" }
  | { type: "upload_started" }
  | { type: "upload_progress"; fraction: number }
  | { type: "starting" }
  | { type: "session_created"; session: SessionInfo; now: number }
  | { type: "stats"; stats: LiveStats; now: number }
  | { type: "event"; event: LiveEvent }
  | { type: "connection"; state: ConnectionState }
  | { type: "failed"; message: string }
  | { type: "stopped" }
  | { type: "csv_saved"; url: string };

export const MAX_EVENTS = 50;
export const MAX_HISTORY_POINTS = 600;
/** Sample at most once per second unless a count changes. */
const SAMPLE_INTERVAL_S = 1;

export const initialSessionState: SessionState = {
  phase: "idle",
  session: null,
  stats: null,
  events: [],
  history: [],
  connection: "closed",
  uploadProgress: 0,
  error: null,
  startedAt: null,
  savedCsvUrl: null,
};

export const ACTIVE_PHASES: ReadonlySet<Phase> = new Set(["uploading", "starting", "running"]);

function appendPoint(history: CountPoint[], point: CountPoint): CountPoint[] {
  const last = history.at(-1);
  if (last) {
    const changed = last.in !== point.in || last.out !== point.out;
    if (!changed && point.t - last.t < SAMPLE_INTERVAL_S) return history;
  }
  const next = [...history, point];
  return next.length > MAX_HISTORY_POINTS ? next.slice(-MAX_HISTORY_POINTS) : next;
}

function phaseFromStats(stats: LiveStats): Phase {
  return stats.status === "starting" ? "starting" : stats.status;
}

export function sessionReducer(state: SessionState, action: SessionAction): SessionState {
  switch (action.type) {
    case "reset":
      return initialSessionState;
    case "upload_started":
      return { ...initialSessionState, phase: "uploading" };
    case "upload_progress":
      return { ...state, uploadProgress: Math.min(1, Math.max(0, action.fraction)) };
    case "starting":
      // A new session starts clean: nothing (counts, crossings, saved CSV)
      // may carry over from the previous one.
      return { ...initialSessionState, phase: "starting", uploadProgress: 1 };
    case "session_created":
      return {
        ...state,
        phase: "starting",
        session: action.session,
        startedAt: action.now,
        history: [{ t: 0, in: 0, out: 0 }],
      };
    case "stats": {
      // Ignore late messages once the user stopped or the session failed locally.
      if (state.phase === "stopped" || state.phase === "idle") return state;
      const { stats } = action;
      // Plot against the position in the source, the same clock crossings are
      // timed with; processing can run slower than real time.
      const t = stats.position_s;
      const history = appendPoint(state.history, {
        t: Math.round(t * 10) / 10,
        in: stats.counts.in_total,
        out: stats.counts.out_total,
      });
      const phase = phaseFromStats(stats);
      return {
        ...state,
        stats,
        history,
        phase,
        error: phase === "failed" ? (stats.message ?? "Processing stopped unexpectedly.") : null,
      };
    }
    case "event":
      if (action.event.event !== "line_crossed") return state;
      return { ...state, events: [action.event, ...state.events].slice(0, MAX_EVENTS) };
    case "connection":
      return { ...state, connection: action.state };
    case "failed":
      return { ...state, phase: "failed", error: action.message };
    case "stopped":
      return { ...state, phase: "stopped", connection: "closed" };
    case "csv_saved":
      return { ...state, savedCsvUrl: action.url };
  }
}
