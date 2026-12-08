# ADR 0001: Frame-processing pipeline with a framework-free core

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The same detection, tracking and analytics logic must power two front doors: a
CLI that writes an annotated video, and a web server that streams to a
dashboard. Each stage (input, detection, tracking, analytics, drawing, output)
has several realistic implementations we may want to swap.

## Decision

- Model processing as a **pipeline**: `VideoSource → Detector → Tracker →
  Analyzers → Renderer → Sinks`, wired by a `PipelineBuilder` from config.
- Stages talk only through small immutable domain types (`Detection`, `Track`,
  `VideoFrame`, events) and small `Protocol` interfaces.
- `tracker/core` must not import FastAPI or any web framework.
- Analyzers never draw; the renderer is the only stage that touches pixels.
- Line and zone coordinates are **normalised to [0, 1]** in config, so they
  stay valid when the input resolution or resize setting changes.

## Consequences

- The CLI and web mode reuse the same core with different sinks.
- Each stage is unit-testable with fakes (no webcam, no model download).
- Adapters are needed at the edges to convert library outputs, a small cost
  for keeping third-party types out of the core.
