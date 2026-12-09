import { Moon, Sun } from "lucide-react";
import { lazy, Suspense, useEffect, useRef } from "react";

import { Banner } from "./components/ui/Banner";
import { StatusPill, type StatusTone } from "./components/ui/StatusPill";
import { useToast } from "./components/ui/Toast";
import { ControlsPanel } from "./features/controls/ControlsPanel";
import type { Phase } from "./features/session/sessionReducer";
import { useServerHealth, type ServerStatus } from "./features/session/useServerHealth";
import { useSession } from "./features/session/useSession";
import { CrossingAnnouncer } from "./features/stats/CrossingAnnouncer";
import { RecentCrossings } from "./features/stats/RecentCrossings";
import { TallyReadout } from "./features/stats/TallyReadout";
import { ZoneStats } from "./features/stats/ZoneStats";
import { VideoPanel } from "./features/stream/VideoPanel";
import { useTheme } from "./lib/theme";
import type { ConnectionState } from "./api/socket";

// Recharts is the largest dependency: load the chart after the first paint.
const CountsChart = lazy(async () => {
  const module = await import("./features/stats/CountsChart");
  return { default: module.CountsChart };
});

function statusOf(
  server: ServerStatus,
  phase: Phase,
  connection: ConnectionState,
): { tone: StatusTone; label: string } {
  if (connection === "reconnecting") return { tone: "busy", label: "Reconnecting" };
  switch (phase) {
    case "uploading":
      return { tone: "busy", label: "Uploading" };
    case "starting":
      return { tone: "busy", label: "Starting" };
    case "running":
      return { tone: "live", label: "Live" };
    case "finished":
      return { tone: "done", label: "Finished" };
    case "failed":
      return { tone: "error", label: "Stopped with an error" };
    case "idle":
    case "stopped":
      break;
  }
  if (server === "checking") return { tone: "busy", label: "Connecting" };
  if (server === "unreachable") return { tone: "error", label: "Server offline" };
  if (server === "loading_model") return { tone: "busy", label: "Loading model" };
  return { tone: "idle", label: "Ready" };
}

const PHASE_TOASTS: Partial<Record<Phase, string>> = {
  running: "Counting started",
  finished: "Video finished. The CSV has every crossing.",
  stopped: "Stopped",
};

export function App() {
  const { theme, toggle } = useTheme();
  const { status: serverStatus, retry } = useServerHealth();
  const { state, start, stop, reset, isActive } = useSession();
  const { notify } = useToast();
  const previousPhase = useRef<Phase>(state.phase);

  useEffect(() => {
    if (state.phase !== previousPhase.current) {
      const message = PHASE_TOASTS[state.phase];
      if (message) notify(message);
      previousPhase.current = state.phase;
    }
  }, [state.phase, notify]);

  const pill = statusOf(serverStatus, state.phase, state.connection);
  const canStart = serverStatus === "ready";
  const statsLoading = state.phase === "starting" && state.stats === null;

  return (
    <div className="mx-auto flex min-h-dvh max-w-7xl flex-col px-4 sm:px-6 lg:px-8">
      <header className="flex items-center gap-3 py-4">
        <span aria-hidden className="h-6 w-1.5 rounded-full bg-signal" />
        <h1 className="text-xl font-bold tracking-tight text-ink">Line counter</h1>
        <div className="ml-auto flex items-center gap-2">
          <StatusPill tone={pill.tone} label={pill.label} />
          <button
            type="button"
            onClick={toggle}
            className="inline-flex size-11 items-center justify-center rounded-md text-ink hover:bg-sunken"
            aria-label={theme === "dark" ? "Use light theme" : "Use dark theme"}
          >
            {theme === "dark" ? <Sun aria-hidden size={20} /> : <Moon aria-hidden size={20} />}
          </button>
        </div>
      </header>

      <main className="grid flex-1 grid-cols-1 gap-x-8 gap-y-6 pb-10 [grid-template-areas:'video''tally''controls''chart''events'] lg:grid-cols-[minmax(0,1fr)_22rem] lg:[grid-template-areas:'video_controls''tally_controls''chart_events']">
        <div className="[grid-area:video]">
          <VideoPanel
            phase={state.phase}
            session={state.session}
            serverStatus={serverStatus}
            connection={state.connection}
            uploadProgress={state.uploadProgress}
            error={state.error}
            onRetryServer={retry}
            onReset={reset}
          />
        </div>

        <div className="[grid-area:tally]">
          <TallyReadout stats={state.stats} loading={statsLoading} />
        </div>

        <aside
          aria-label="Session settings"
          className="flex flex-col gap-4 [grid-area:controls] lg:border-l lg:border-rule lg:pl-8"
        >
          {serverStatus === "loading_model" && (
            <Banner tone="info" title="Getting the detector ready">
              You can start as soon as it's loaded.
            </Banner>
          )}
          <ControlsPanel
            isActive={isActive}
            canStart={canStart}
            onStart={(options) => {
              void start(options); // failures are reported through the session state
            }}
            onStop={stop}
          />
        </aside>

        <div className="[grid-area:chart]">
          <Suspense fallback={<div aria-hidden className="h-64 skeleton rounded-md" />}>
            <CountsChart history={state.history} hasSession={state.session !== null} />
          </Suspense>
        </div>

        <div className="flex flex-col gap-6 [grid-area:events] lg:border-l lg:border-rule lg:pl-8">
          <ZoneStats zones={state.stats?.zones ?? []} />
          <RecentCrossings
            events={state.events}
            csvUrl={
              state.savedCsvUrl ??
              (state.session && state.phase !== "stopped" ? state.session.links.events_csv : null)
            }
          />
        </div>
      </main>

      <footer className="border-t border-rule py-4 text-xs text-ink-muted">
        Video is processed on this server and the session is deleted when you stop. Sample video:
        Intel IoT DevKit, CC BY 4.0.
      </footer>

      <CrossingAnnouncer latest={state.events[0]} stats={state.stats} />
    </div>
  );
}
