/**
 * Server readiness, checked on load and re-checked until the model is ready.
 */
import { useCallback, useEffect, useState } from "react";

import { ApiError } from "../../api/client";
import { getHealth } from "../../api/sessions";

export type ServerStatus = "checking" | "unreachable" | "loading_model" | "ready";

const RETRY_MS = 3000;

export function useServerHealth(pollMs: number = RETRY_MS) {
  const [status, setStatus] = useState<ServerStatus>("checking");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;

    getHealth(controller.signal)
      .then((health) => {
        setStatus(health.model_loaded ? "ready" : "loading_model");
        if (!health.model_loaded) {
          timer = setTimeout(() => {
            setAttempt((n) => n + 1);
          }, pollMs);
        }
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setStatus(
          error instanceof ApiError && !error.isNetworkError ? "loading_model" : "unreachable",
        );
        timer = setTimeout(() => {
          setAttempt((n) => n + 1);
        }, pollMs);
      });

    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [attempt, pollMs]);

  const retry = useCallback(() => {
    setStatus("checking");
    setAttempt((n) => n + 1);
  }, []);

  return { status, retry };
}
