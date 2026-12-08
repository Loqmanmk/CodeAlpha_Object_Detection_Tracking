# ADR 0002: Strategy + Factory/Registry for detectors and trackers

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The default stack is YOLO26n + Deep SORT, but the spec requires SORT/ByteTrack
as an alternative chosen in config, and new detectors or analyzers should not
require editing the pipeline (Open/Closed principle).

## Decision

- `Detector` and `Tracker` are **Strategy** interfaces (`Protocol`s) with one
  method each (`detect`, `update`).
- Concrete strategies are **Adapters** that convert library output into our
  `Detection` / `Track` dataclasses (pixel `xyxy`), so every implementation is
  substitutable (Liskov).
- A **Factory + Registry** per family maps the YAML `name` to a class. Adding an
  implementation means writing one class and registering it.
- Protocols are structural: implementations do not inherit from our code.

## Consequences

- Swapping trackers is a one-line config change; benchmarks can compare them.
- Optional capabilities (e.g. `Warmable`) are separate Protocols, so simple
  implementations are not forced to stub methods they do not need.
