# ADR 0007: SORT and ByteTrack as alternative trackers, and zone dwell time

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

The spec asks for SORT or ByteTrack as an alternative to Deep SORT, chosen in
config, and for optional time-in-zone analytics. The README benchmark compares
trackers, so the alternatives must be selectable without code changes.

## Decisions

- **Three trackers behind one `Tracker` protocol**, registered in
  `TrackerFactory`: `deepsort` (default), `sort` and `bytetrack`. Selection is
  `tracker.name` in YAML, `--tracker` in the CLI, or `tracker` in the API.
- **SORT is implemented here** (about 120 lines: constant-velocity Kalman
  filter + IoU matching with the Hungarian algorithm from scipy). It is small,
  dependency-free beyond scipy, fully unit-tested, and the classic baseline.
  Unlike the original, matching is class-aware so a person never inherits a
  car's ID.
- **ByteTrack reuses ultralytics' implementation** through an Adapter
  (`DetectionBatch` in, `Track` out) rather than a copy. It needs the `lap`
  package, declared explicitly because ultralytics' auto-install is disabled
  in our images. Its second matching stage uses low-score detections, so it
  only helps if `detector.confidence` is lowered towards `track_low_thresh`.
- **Zone dwell** uses the same bottom-centre anchor and normalised coordinates
  as the line counter. Points on the border count as inside (no flapping on
  the edge). A track that disappears is closed at the moment it was last seen,
  so the time spent waiting to forget it is not counted as dwell. Exits found
  that way are written slightly later than they happened, so event rows in the
  CSV are not strictly in time order; each row carries its own timestamp.

## Measured on the sample video (CPU, Docker, YOLO26n)

| Tracker | FPS | Tracked objects | Line counts |
|---|---|---|---|
| Deep SORT | 9.6 | 10 | OUT 3 |
| ByteTrack | 11.8 | 8 | OUT 3 |
| SORT | 11.9 | 7 | OUT 3 |

Deep SORT pays about 20% speed for its appearance model; all three agree on
the counts here. A fuller benchmark is part of the README.
