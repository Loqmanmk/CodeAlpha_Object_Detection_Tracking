# ADR 0006: Web sessions, streaming and API security

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Web mode runs a detection pipeline per viewer and streams the result. The
spec asks for a stateless, horizontally scalable API, but a live video
pipeline is inherently stateful (open capture, model in memory, tracker state).

## Decisions

**Sessions live in the API process.** Each session owns a pipeline thread, an
MJPEG sink, an event bus and a bounded event history. Everything else
(configuration, rate-limit counters, upload metadata) is external or
reproducible. Running several instances therefore needs **sticky routing per
session id** at the load balancer; the cache (`memory://` -> `redis://`) and
the rate limiter already share state across instances via configuration.

**Producer-Consumer everywhere.** Inference never runs on the event loop.
Frames reach viewers through size-1 queues (newest frame wins), events cross
threads with `call_soon_threadsafe` into bounded queues. A slow client can
never slow the video or other clients.

**Browser webcam = just another `VideoSource`.** Docker Desktop cannot access
the host camera, so the browser sends JPEG frames over the WebSocket into
`BrowserWebSocketSource`. Closing that WebSocket stops the session.

**Uploads are the raw request body**, not multipart, so the 200 MB limit is
enforced while streaming. Content-Type allow-list, magic-byte check, OpenCV
decode check, random server-side names outside the web root, deletion when
the session ends or after a TTL.

**SSRF guard for stream URLs.** Only rtsp/http/https; every resolved address
must be public unless `TRACKER_WEB_ALLOW_PRIVATE_STREAM_HOSTS=true`.

**Rate limiting with `limits`** rather than `slowapi`: slowapi uses
`asyncio.iscoroutinefunction`, deprecated in Python 3.14 (removed in 3.16).

**Other protections:** explicit CORS allow-list (never `*`), WebSocket Origin
check (cross-site WebSocket hijacking), per-client and global session limits,
idle and maximum-duration timeouts, security headers on every response, one
error shape with a request id and no internal details.

## Consequences

- Simple, testable code; horizontal scaling needs sticky sessions.
- Session ids are unguessable 128-bit capabilities; there are no user accounts.
  Adding authentication later means checking ownership in `SessionService`.
