import { CircleAlert, LoaderCircle, RotateCcw, ServerOff, WifiOff } from "lucide-react";
import { useState, type ReactNode } from "react";

import type { SessionInfo } from "../../api/schemas";
import type { ConnectionState } from "../../api/socket";
import { Button } from "../../components/ui/Button";
import { formatPercent } from "../../lib/format";
import type { Phase } from "../session/sessionReducer";
import type { ServerStatus } from "../session/useServerHealth";

interface VideoPanelProps {
  phase: Phase;
  session: SessionInfo | null;
  serverStatus: ServerStatus;
  connection: ConnectionState;
  uploadProgress: number;
  error: string | null;
  onRetryServer: () => void;
  onReset: () => void;
}

function Overlay({
  icon,
  title,
  children,
}: {
  icon?: ReactNode;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center">
      {icon}
      <p className="text-lg font-semibold text-monitor-ink">{title}</p>
      {children && <div className="max-w-sm text-sm text-monitor-ink/75">{children}</div>}
    </div>
  );
}

/** The always-dark "monitor" that shows the annotated stream and every state around it. */
export function VideoPanel({
  phase,
  session,
  serverStatus,
  connection,
  uploadProgress,
  error,
  onRetryServer,
  onReset,
}: VideoPanelProps) {
  const [brokenStream, setBrokenStream] = useState<string | null>(null);
  const showStream =
    session !== null &&
    (phase === "starting" || phase === "running" || phase === "finished" || phase === "failed");

  let overlay: ReactNode = null;
  if (serverStatus === "unreachable" && phase === "idle") {
    overlay = (
      <Overlay
        icon={<ServerOff aria-hidden size={28} className="text-monitor-ink/70" />}
        title="Can't reach the server"
      >
        <p>Check that the backend is running, then try again.</p>
        <Button variant="secondary" className="mt-4" onClick={onRetryServer}>
          Try again
        </Button>
      </Overlay>
    );
  } else if (serverStatus === "loading_model" && phase === "idle") {
    overlay = (
      <Overlay
        icon={<LoaderCircle aria-hidden size={28} className="animate-spin text-signal" />}
        title="Getting the detector ready"
      >
        The model loads once when the server starts. This page checks again every few seconds.
      </Overlay>
    );
  } else if (phase === "idle" || phase === "stopped") {
    overlay = (
      <Overlay title={phase === "stopped" ? "Stopped" : "Nothing playing yet"}>
        Pick a video source and press Start counting. Objects that cross the yellow line are
        counted.
      </Overlay>
    );
  } else if (phase === "uploading") {
    overlay = (
      <Overlay title="Uploading your video">
        <div
          role="progressbar"
          aria-label="Upload progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(uploadProgress * 100)}
          className="mx-auto mt-1 h-1.5 w-56 overflow-hidden rounded-full bg-monitor-ink/15"
        >
          <div
            className="h-full rounded-full bg-signal transition-[width] duration-(--duration-base)"
            style={{ width: `${uploadProgress * 100}%` }}
          />
        </div>
        <p className="mt-2 tabular">{formatPercent(uploadProgress)}</p>
      </Overlay>
    );
  } else if (phase === "failed" && !session) {
    overlay = (
      <Overlay
        icon={<CircleAlert aria-hidden size={28} className="text-danger" />}
        title="Couldn't start"
      >
        <p>{error}</p>
        <Button
          variant="secondary"
          className="mt-4"
          onClick={onReset}
          icon={<RotateCcw aria-hidden size={16} />}
        >
          Try again
        </Button>
      </Overlay>
    );
  }

  const streamBroken = session !== null && brokenStream === session.session_id;

  return (
    <div className="relative overflow-hidden rounded-lg bg-monitor shadow-raised">
      <div className="relative aspect-video">
        {phase === "starting" && !streamBroken && (
          <div aria-hidden className="absolute inset-0 skeleton opacity-20" />
        )}
        {showStream && !streamBroken && (
          <img
            key={session.session_id}
            src={session.links.stream}
            alt="Live video with detected objects, their track numbers and the counting line"
            className="absolute inset-0 size-full object-contain"
            onError={() => {
              setBrokenStream(session.session_id);
            }}
          />
        )}
        {streamBroken && (phase === "running" || phase === "starting") && (
          <Overlay
            icon={<WifiOff aria-hidden size={28} className="text-monitor-ink/70" />}
            title="The video stream stopped"
          >
            Counting may still be running. Stop and start again to reconnect the video.
          </Overlay>
        )}
        {overlay}
      </div>

      {connection === "reconnecting" && (
        <div
          role="status"
          className="absolute inset-x-0 top-0 flex items-center justify-center gap-2 bg-warn-soft px-3 py-1.5 text-sm text-ink"
        >
          <LoaderCircle aria-hidden size={14} className="animate-spin" />
          Connection lost. Reconnecting…
        </div>
      )}
      {phase === "failed" && session && error && (
        <div
          role="alert"
          className="absolute inset-x-0 bottom-0 flex flex-wrap items-center justify-between gap-3 bg-danger-soft px-4 py-2 text-sm text-ink"
        >
          <span className="flex items-center gap-2">
            <CircleAlert aria-hidden size={16} className="shrink-0 text-danger" />
            {error}
          </span>
          <Button variant="secondary" onClick={onReset} icon={<RotateCcw aria-hidden size={16} />}>
            Start over
          </Button>
        </div>
      )}
    </div>
  );
}
