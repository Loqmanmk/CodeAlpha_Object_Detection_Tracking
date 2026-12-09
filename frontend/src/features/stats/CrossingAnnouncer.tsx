import { useEffect, useRef, useState } from "react";

import type { LiveEvent, LiveStats } from "../../api/schemas";
import { sentenceCase } from "../../lib/format";

export const MIN_ANNOUNCE_INTERVAL_MS = 2000;

/**
 * Screen-reader announcements for crossings, at most one every two seconds so
 * a busy street does not flood the listener. Only new crossings trigger it;
 * stats updates just keep the totals current.
 */
export function CrossingAnnouncer({
  latest,
  stats,
}: {
  latest: LiveEvent | undefined;
  stats: LiveStats | null;
}) {
  const [message, setMessage] = useState("");
  const statsRef = useRef(stats);
  const lastSpoken = useRef(0);

  useEffect(() => {
    statsRef.current = stats;
  }, [stats]);

  useEffect(() => {
    if (!latest) return;
    const wait = Math.max(0, lastSpoken.current + MIN_ANNOUNCE_INTERVAL_MS - Date.now());
    const timer = setTimeout(() => {
      const counts = statsRef.current?.counts;
      lastSpoken.current = Date.now();
      setMessage(
        `${sentenceCase(latest.class_name)} went ${latest.direction ?? "across"}. ` +
          `In ${counts?.in_total ?? 0}, out ${counts?.out_total ?? 0}.`,
      );
    }, wait);
    return () => {
      clearTimeout(timer);
    };
  }, [latest]);

  return (
    <p aria-live="polite" className="sr-only">
      {message}
    </p>
  );
}
