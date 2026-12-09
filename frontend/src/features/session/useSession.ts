/**
 * Orchestrates one session: optional upload, create, live socket, optional
 * camera, and stop. All effects are torn down on stop and on unmount so the
 * camera light never stays on and no socket is left open.
 */
import { useCallback, useEffect, useReducer, useRef } from "react";

import { ApiError } from "../../api/client";
import {
  createSession,
  deleteSession,
  downloadEventsCsv,
  uploadVideo,
  websocketUrl,
  type SessionSource,
  type TrackerName,
  type UploadHandle,
} from "../../api/sessions";
import { SessionSocket } from "../../api/socket";
import { CameraCapture, CameraError } from "../stream/cameraCapture";
import { ACTIVE_PHASES, initialSessionState, sessionReducer } from "./sessionReducer";

export type StartSource =
  | { kind: "demo" }
  | { kind: "upload"; file: File }
  | { kind: "stream"; url: string }
  | { kind: "browser" };

export interface StartOptions {
  source: StartSource;
  classes: string[];
  confidence: number;
  tracker: TrackerName;
}

function messageFor(error: unknown): string {
  if (error instanceof ApiError || error instanceof CameraError) return error.message;
  return "Something went wrong. Please try again.";
}

function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function useSession() {
  const [state, dispatch] = useReducer(sessionReducer, initialSessionState);
  const socketRef = useRef<SessionSocket | null>(null);
  const cameraRef = useRef<CameraCapture | null>(null);
  const uploadRef = useRef<UploadHandle | null>(null);
  const sessionIdRef = useRef<string | null>(null);
  const csvPathRef = useRef<string | null>(null);
  const runRef = useRef(0); // invalidates async work from a previous start/stop

  const teardown = useCallback(() => {
    uploadRef.current?.cancel();
    uploadRef.current = null;
    cameraRef.current?.stop();
    cameraRef.current = null;
    socketRef.current?.close();
    socketRef.current = null;
  }, []);

  const releaseServerSession = useCallback(() => {
    const id = sessionIdRef.current;
    sessionIdRef.current = null;
    csvPathRef.current = null;
    if (id) {
      // Best effort: the server also stops idle sessions on its own.
      deleteSession(id).catch(() => undefined);
    }
  }, []);

  const start = useCallback(
    async (options: StartOptions) => {
      teardown();
      releaseServerSession();
      const run = ++runRef.current;
      const stale = () => run !== runRef.current;

      try {
        let source: SessionSource;
        if (options.source.kind === "upload") {
          dispatch({ type: "upload_started" });
          const handle = uploadVideo(options.source.file, (fraction) => {
            if (!stale()) dispatch({ type: "upload_progress", fraction });
          });
          uploadRef.current = handle;
          const upload = await handle.promise;
          uploadRef.current = null;
          source = { kind: "upload", upload_id: upload.upload_id };
        } else {
          source = options.source;
        }
        if (stale()) return;

        dispatch({ type: "starting" });
        const session = await createSession({
          source,
          classes: options.classes,
          confidence: options.confidence,
          tracker: options.tracker,
        });
        if (stale()) {
          deleteSession(session.session_id).catch(() => undefined);
          return;
        }
        sessionIdRef.current = session.session_id;
        csvPathRef.current = session.links.events_csv;
        dispatch({ type: "session_created", session, now: Date.now() });

        const socket = new SessionSocket(websocketUrl(session.links.websocket), {
          onMessage: (message) => {
            if (stale()) return;
            if (message.type === "stats")
              dispatch({ type: "stats", stats: message, now: Date.now() });
            else dispatch({ type: "event", event: message });
          },
          onStateChange: (connection) => {
            if (!stale()) dispatch({ type: "connection", state: connection });
          },
          onGiveUp: (reason) => {
            if (stale()) return;
            cameraRef.current?.stop();
            dispatch({
              type: "failed",
              message:
                reason === "session_gone"
                  ? "This session has ended. Start a new one to keep counting."
                  : "Lost the connection to the server. Check your network and start again.",
            });
          },
        });
        socketRef.current = socket;
        socket.connect();

        if (options.source.kind === "browser") {
          const camera = new CameraCapture();
          cameraRef.current = camera;
          await camera.start((frame) => socket.sendFrame(frame));
        }
      } catch (error) {
        if (stale() || isAbort(error)) return;
        teardown();
        releaseServerSession();
        dispatch({ type: "failed", message: messageFor(error) });
      }
    },
    [teardown, releaseServerSession],
  );

  const stop = useCallback(() => {
    const run = ++runRef.current;
    teardown();
    const id = sessionIdRef.current;
    const csvPath = csvPathRef.current;
    sessionIdRef.current = null;
    csvPathRef.current = null;
    dispatch({ type: "stopped" });
    if (!id) return;
    // Keep a local copy of every crossing before the server forgets the session,
    // so "Download CSV" keeps working after Stop.
    void (async () => {
      try {
        if (csvPath) {
          const blob = await downloadEventsCsv(csvPath);
          if (run === runRef.current)
            dispatch({ type: "csv_saved", url: URL.createObjectURL(blob) });
        }
      } catch {
        // Releasing the session matters more than the copy.
      } finally {
        deleteSession(id).catch(() => undefined);
      }
    })();
  }, [teardown]);

  const reset = useCallback(() => {
    runRef.current += 1;
    teardown();
    releaseServerSession();
    dispatch({ type: "reset" });
  }, [teardown, releaseServerSession]);

  // Leaving the page: release the camera, the socket and the server session.
  // This listens for `pagehide` rather than relying on effect clean-up, which
  // React also runs in development (Strict Mode, Fast Refresh) while the page
  // stays open; that would silently end a session the screen still shows.
  useEffect(() => {
    const onPageHide = () => {
      runRef.current += 1;
      teardown();
      const id = sessionIdRef.current;
      sessionIdRef.current = null;
      // keepalive lets the request finish after the page is gone.
      if (id) deleteSession(id, { keepalive: true }).catch(() => undefined);
    };
    window.addEventListener("pagehide", onPageHide);
    return () => {
      window.removeEventListener("pagehide", onPageHide);
    };
  }, [teardown]);

  // Free the local CSV copy when it is replaced or the session is reset.
  useEffect(() => {
    const url = state.savedCsvUrl;
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [state.savedCsvUrl]);

  return { state, start, stop, reset, isActive: ACTIVE_PHASES.has(state.phase) };
}
