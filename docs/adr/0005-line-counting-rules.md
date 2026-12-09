# ADR 0005: Line-crossing counting rules and the event bus

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Counting must be predictable for people reading the dashboard: box jitter,
objects stopping on the line, or walking past the line's ends must not
inflate the numbers. Several consumers (CSV export, WebSocket stats, alerts)
need to react to each crossing without the counter knowing about them.

## Decision

- **Anchor point:** the bottom-centre of the box (where the object touches the
  ground), in normalised `[0, 1]` coordinates so the line works at any resolution.
- **Crossing:** the anchor changes side *and* its path intersects the drawn
  segment. Points exactly on the line are ignored until the object is clearly
  on one side, so touching and going back is not a crossing.
- **Direction:** walking from `start` to `end`, moving from the left-hand side
  to the right-hand side is `in`. The video draws an arrow on the `in` side.
- **Each track ID counts at most once per direction.** A person can be counted
  `in` and later `out`, but lingering on the line cannot add more counts.
- **Observer:** the counter publishes `LineCrossed` events on an `EventBus`.
  Subscribers (the CSV logger now, the WebSocket broadcaster later) are
  isolated: a failing subscriber is logged and never stops the pipeline.
- **CSV export** neutralises spreadsheet formula injection (OWASP) by
  prefixing text cells that start with `= + - @`.

## Consequences

- Totals are stable under jitter; a round trip is reported as one `in` and one `out`.
- If a use case needs *every* crossing counted, it is a one-line change in
  `LineCounter._register`, exposed as a config flag.
