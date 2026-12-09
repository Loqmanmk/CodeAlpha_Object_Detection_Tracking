import type { TrackerName } from "../api/sessions";

/** The tracking methods the server offers, described by what users notice. */
export const TRACKERS: readonly { id: TrackerName; label: string; hint: string }[] = [
  {
    id: "deepsort",
    label: "Deep SORT",
    hint: "Matches by motion and appearance. Steadiest IDs, slowest.",
  },
  {
    id: "bytetrack",
    label: "ByteTrack",
    hint: "Keeps IDs through short hiding. Fast.",
  },
  {
    id: "sort",
    label: "SORT",
    hint: "Matches by motion only. Fastest, more ID changes in crowds.",
  },
];

export const DEFAULT_TRACKER: TrackerName = "deepsort";
