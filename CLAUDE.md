# Project Spec: Real-time Object Detection & Tracking

---

## 0. Instructions for Claude Code

You are a senior computer-vision and full-stack engineer. Build this project **phase by phase** (Section 10).
- Before coding, show me the folder tree and a short plan, then wait for my "OK".
- After each phase, run the linters and tests, fix any failures, and give me a short summary plus the commands to run the app.
- **Git: do NOT run any git commands** (no `git init`, `add`, `commit`, `branch`, `checkout`, `merge` or `push`, and no `gh`). I manage the repository and push to GitHub myself. At the end of each phase, give me the list of changed files and **suggest** a commit message in Conventional Commits style. Do not add any "Co-Authored-By" line anywhere.
- Create a proper `.gitignore` (Python, Node, `.env`, `*.pt` model weights, `samples/*.mp4`, output videos, `*.csv` exports) so I can commit safely.
- Do not add features beyond this spec without asking. All parameters go in config, not in code.
- It must run on a **normal laptop CPU** (default model: **`yolo26n`**, the latest stable Ultralytics YOLO, which is NMS-free and fast on CPU, via `ultralytics>=8.4`; `yolo11n` is the fallback). A GPU is optional.

## 0.1 Technology versions (latest stable only)

- Use the **latest stable release** of every tool and library. Never use alpha, beta, RC or canary versions, and never use old majors.
- At the start of Phase 1, **check the current stable version of each dependency** (on npm or PyPI) and show me the list before installing it.
- Baseline as of Dec 2026, which is the minimum:
  - **React 19.3+**
  - **Vite 8+**
  - **TypeScript**, latest stable
  - **Tailwind CSS v4+**
  - **Node.js**, current Active LTS
  - **Python 3.14** (fall back to 3.13 only if a required ML library has no 3.14 wheels; tell me if that happens)
  - FastAPI, Pydantic v2 and SQLModel, all latest stable
- Python packages: use **uv** (`pyproject.toml` + `uv.lock`). Frontend: use **pnpm** with a committed lockfile. Pin exact versions through the lockfiles so builds are reproducible.
- Use only current APIs. Do not use deprecated patterns, for example Pydantic v1 syntax, `@app.on_event` (use lifespan instead), React class components, or `forwardRef` where React 19 does not need it.

## 0.2 Product & UX design (act as a senior product designer)

You are also an **expert product designer**. The UI must look like a real, polished product, not a tutorial demo.
- **Design system first**: before building screens, define design tokens (colours, typography scale, spacing, radius, shadows, motion durations) as Tailwind theme variables. Reuse them everywhere and use no random values.
- **Visual identity**: choose a deliberate, modern look with one accent colour, a good font pairing (for example Inter or Geist for UI and a mono font for code or IDs), generous whitespace, and a clear hierarchy. Avoid a generic "template" look.
- **Every state is designed**: empty, loading (skeletons, not just spinners), success, error (friendly message plus a retry action) and offline/slow.
- **Micro-interactions**: subtle transitions (150–250 ms), hover and focus states, and toasts for feedback. Respect `prefers-reduced-motion`.
- **Light and dark mode** that follows the system setting and can be toggled.
- **Responsive**: mobile-first, tested at 375 px, 768 px and 1280 px.
- **Accessibility (WCAG 2.2 AA)**: semantic HTML, labels, visible focus rings, full keyboard navigation, colour contrast ≥ 4.5:1, `aria-live` for dynamic results.
- **UX writing**: short, clear, human labels and error messages, with no technical jargon shown to users.
- Before the frontend phase, describe the layout of each screen in words (a wireframe), then build it.

## 0.3 Security (OWASP-minded)

- **Secrets** live only in environment variables, with `.env` in `.gitignore` and a `.env.example` containing placeholders. Validate settings at startup and fail fast if a required value is missing.
- **Input validation** on both client and server (Pydantic and Zod), with length limits and an allow-list for enums and language codes.
- **CORS**: an explicit allow-list of origins, never `*` in production.
- **Rate limiting** on public endpoints (for example `slowapi`), returning 429 with a clear message.
- **Security headers** (CSP, X-Content-Type-Options, Referrer-Policy, X-Frame-Options) from a middleware, plus HTTPS in deployment.
- **Errors**: never leak stack traces or internal details to clients. Log them server-side with a request id.
- **Dependencies**: `pip-audit` and `pnpm audit` run in CI, with Dependabot (or Renovate) config included.
- **Docker**: multi-stage builds, slim base images, **non-root user**, no secrets in images, and a healthcheck.
- **Never log** user text in full or any secrets. Log metadata only.

## 0.4 Maintainability & scalability

- **Stateless API** (no in-memory user state that breaks with multiple instances). Configuration comes from the environment (12-factor).
- **Async I/O** for network calls. Run CPU-heavy model inference in a thread pool so the event loop is never blocked.
- **Caching layer behind an interface** (in-memory by default, Redis-ready through config) so it can scale without code changes.
- **API versioning** (`/api/v1`), OpenAPI docs, and consistent error and response shapes.
- **Observability**: structured JSON logs, a request id middleware, a `/health` endpoint (liveness) and a `/ready` endpoint (models loaded).
- **Code organisation by feature**, small modules, and no circular imports. Write docstrings for public classes and functions explaining *why*, not *what*.
- **Pre-commit hooks** (ruff, formatting, type check) and an **ADR folder** (`docs/adr/`) with short notes for key decisions (for example "Why Strategy for providers").
- Do not mention Claude, Claude Code, or AI assistance anywhere in the code, comments, README or commit message suggestions.

## 0.5 Docker-only development (nothing installed on my PC)

My PC has only **Docker Desktop, Git and my code editor**. I do **not** want Python, Node, uv, pnpm or any library installed or upgraded locally.
- **Everything runs in containers**: the dev servers, tests, linters, type checks, package installs and scripts. Never run `pip`, `uv`, `npm`, `pnpm`, `python` or `node` directly on my machine.
- Provide **two compose setups**:
  - `docker-compose.yml` for **development**: source code bind-mounted with **hot reload** (`uvicorn --reload`, Vite dev server with `server.host = true` and file polling if needed on Windows). `node_modules` and `.venv` live in **named volumes**, not on my disk.
  - `docker-compose.prod.yml` for **production**: multi-stage builds, non-root user, no dev tools, and the frontend built and served by Nginx (or Caddy).
- Use **named volumes** for SQLite data and model caches (Hugging Face / Ultralytics weights) so models are downloaded only once.
- Pin base images to the stable version (for example `python:3.14-slim`, `node:<active-LTS>-alpine`). Do not use `latest` tags.
- Add a **`Makefile`** (and a `tasks.ps1` equivalent for Windows PowerShell) with short commands that wrap Docker:
  `make up`, `make down`, `make logs`, `make test`, `make lint`, `make format`, `make shell-backend`, `make add-py pkg=...`, `make add-js pkg=...`.
  Adding a dependency must happen **inside the container** and update the lockfile in the repo.
- Pre-commit checks run in a container too (`make check`), so I don't need pre-commit installed locally.
- Optionally, add a `.devcontainer/devcontainer.json` so VS Code can open the project inside the container.
- In every phase summary, give me **only Docker/make commands** to run, test and stop the app.

## 1. Goal

A real-time system that reads video from a **webcam or a video file**, **detects** objects with a pre-trained YOLO model, **tracks** them across frames with persistent IDs, and **analyses** them, for example by counting people or cars that cross a line or by measuring time spent in a zone. Results appear both in an OpenCV window (CLI mode) and in a **live web dashboard**.
**Core requirements** (must never be dropped): OpenCV video input (webcam or file), a pre-trained YOLO model, per-frame detection with bounding boxes, tracking with **SORT or Deep SORT**, and real-time display with labels and **tracking IDs**.

## 2. Features

**Must have (MVP)**
1. Video sources: a **video file** (the default, which always works in Docker), the **browser webcam**, or an RTSP/HTTP URL.
   - **Webcam through the browser (important):** Docker Desktop on Windows/macOS cannot access the host webcam. So the React app captures the camera with `getUserMedia`, sends JPEG frames (for example 640 px at about 10–15 fps) over **WebSocket** to the backend, and receives annotated frames and stats back. Implement this as a `BrowserWebSocketSource` that implements the same `VideoSource` interface. It also works after deployment, since the user's camera is used, not the server's.
   - A direct `cv2.VideoCapture(0)` webcam source still exists for Linux (`--device /dev/video0` in a compose override), but it is optional.
2. Detection: Ultralytics YOLO (pre-trained on COCO), with a configurable confidence threshold, IoU threshold and class filter (for example only `person`, `car`).
3. **Tracking with Deep SORT** (`deep-sort-realtime`) as the default, plus **SORT / ByteTrack** as an alternative selected in config. The detector and tracker must be independent.
4. Rendering: bounding boxes, class label, confidence, **track ID**, a colour per ID, a short motion trail, and an FPS counter.
5. **Analytics**:
   - **Line-crossing counter** (IN/OUT per class), with the line defined in config
   - **Zone dwell time** (how long each ID stays inside a polygon), optional
6. **CLI mode** (runs in Docker): `make run-cli src=samples/demo.mp4` processes a video file and **saves an annotated output video** to `outputs/` (a mounted folder). The live OpenCV window is optional and only used outside Docker.
7. **Web mode**: a FastAPI server streams the annotated video (MJPEG) and pushes live stats (counts, active tracks, FPS) over **WebSocket** to a React dashboard.

**Dashboard (React)**
- A live video panel, counter cards (IN / OUT / currently visible), and a line chart of counts over time (Recharts)
- Controls: choose the source (webcam, or upload a video file), choose classes, set the confidence slider, start/stop
- Export the session's events as CSV

**Nice to have (only if time remains)**
- Draw the counting line or zone directly on the video in the UI
- Alerts when a count passes a threshold

## 3. Tech stack

| Layer | Choice |
|---|---|
| CV core | Python 3.14 (uv), OpenCV, `ultralytics` latest stable (YOLO26n default, YOLO11n alternative), `deep-sort-realtime`, NumPy, `supervision` (optional, for geometry helpers) |
| Backend | FastAPI (MJPEG `StreamingResponse`, WebSocket), Pydantic v2, pydantic-settings, YAML config |
| Frontend | React 19.3+ + TypeScript + Vite 8+, Tailwind CSS v4+, Recharts, Zod |
| Quality | ruff, black, mypy, pytest. ESLint, Prettier, Vitest |
| DevOps | Docker + docker-compose (CPU image), GitHub Actions CI |

## 4. Architecture and design principles

**Core idea: a frame-processing pipeline.** Each stage is a replaceable component.
```
VideoSource → Detector → Tracker → [Analyzers...] → Renderer → [Sinks...]
                                        │                         ├─ WindowSink (cv2.imshow)
                                        └─ emits events ──────────├─ VideoFileSink
                                           (EventBus)             └─ MjpegStreamSink (web)
```
The CV core (`tracker/core`) must **not import FastAPI**, so it can be reused by both the CLI and the web server.

**SOLID, applied**
- **S**: `VideoSource` only reads frames, `Detector` only detects, `Tracker` only assigns IDs, `Analyzer` only computes metrics, and `Renderer` only draws.
- **O**: a new detector (for example Faster R-CNN), tracker or analyzer is a new class registered in the factory, and the pipeline code does not change.
- **L**: all detectors return `list[Detection]` and all trackers return `list[Track]` in the same coordinate format (xyxy, pixels).
- **I**: keep small Protocols, for example `Detector.detect(frame)`, `Tracker.update(detections, frame)`, `Analyzer.process(tracks, frame_idx)` and `FrameSink.write(frame)`.
- **D**: `Pipeline` receives its components through constructor injection. A `PipelineBuilder` wires them from config.

**Design patterns (name them in code comments and the README)**
- **Pipeline / Chain**: `Pipeline.run()` loops over the stages.
- **Strategy**: `Detector` → `YoloDetector` (others optional), and `Tracker` → `DeepSortTracker`, `SortTracker` / `ByteTrackTracker`.
- **Adapter**: wraps the ultralytics and deep-sort-realtime outputs into our domain `Detection` and `Track` dataclasses.
- **Factory + Registry**: `DetectorFactory`, `TrackerFactory` and `AnalyzerFactory` look components up by name from YAML.
- **Builder**: `PipelineBuilder.from_config(cfg).build()`.
- **Observer**: `EventBus`. Analyzers publish `LineCrossed` and `ZoneEntered/Exited` events, and subscribers (WebSocket broadcaster, CSV logger, alert) react.
- **Producer–Consumer**: in web mode the pipeline runs in a background thread and pushes the latest frame into a bounded queue (size 1, dropping old frames) so streaming never blocks processing.

**Domain model (example)**
```python
@dataclass(frozen=True) class Detection: bbox: BBox; confidence: float; class_id: int; class_name: str
@dataclass(frozen=True) class Track: track_id: int; bbox: BBox; class_name: str; confidence: float
@dataclass(frozen=True) class LineCrossed: track_id: int; class_name: str; direction: Literal["in", "out"]; timestamp: float
```

**Performance rules**: optional frame skipping, input resize (for example 640 px), a model warm-up, FPS measured with a moving average, and resources released properly (`with` context managers for video capture and writer).

## 5. Folder structure

```
object-detection-tracking/
├── backend/
│   ├── tracker/
│   │   ├── core/
│   │   │   ├── domain.py          # Detection, Track, BBox, events
│   │   │   ├── interfaces.py      # Protocols
│   │   │   ├── pipeline.py        # Pipeline + PipelineBuilder
│   │   │   ├── events.py          # EventBus
│   │   │   ├── sources/           # file.py, browser_ws.py, stream.py, webcam.py (Linux only)
│   │   │   ├── detectors/         # yolo.py, factory.py
│   │   │   ├── trackers/          # deepsort.py, sort_bytetrack.py, factory.py
│   │   │   ├── analyzers/         # line_counter.py, zone_dwell.py, geometry.py
│   │   │   ├── rendering/         # renderer.py, colors.py
│   │   │   └── sinks/             # window.py, video_file.py, mjpeg.py, csv_logger.py
│   │   ├── config.py              # Pydantic settings loaded from YAML
│   │   ├── cli.py                 # `python -m tracker run ...` (Typer)
│   │   └── web/                   # app.py, routes.py, ws.py, session_manager.py
│   ├── configs/default.yaml
│   ├── samples/                   # short demo video (or a download script)
│   ├── tests/                     # geometry, line-crossing logic, adapters, pipeline with fakes
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/src/  api/, features/stream/, features/stats/, features/controls/, components/ui/
├── docker-compose.yml
├── .github/workflows/ci.yml
└── README.md
```

## 6. API (web mode)

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/sessions` | start a session `{source, classes, conf, tracker}` → `{session_id}` |
| POST | `/api/v1/uploads` | upload a video file and use it as the source (**secure**: max 200 MB, allow-list mp4/avi/mov/webm checked by content type *and* by opening it with OpenCV, random server-side filename, stored outside the web root, auto-deleted after the session) |
| GET | `/api/v1/sessions/{id}/stream` | MJPEG annotated video |
| WS | `/api/v1/sessions/{id}/ws` | live stats JSON every ~0.5 s and events as they happen |
| GET | `/api/v1/sessions/{id}/events.csv` | export events |
| DELETE | `/api/v1/sessions/{id}` | stop and release resources |
| GET | `/api/v1/health` | liveness, model loaded, device (cpu/cuda) |

**Security specifics**: validate RTSP/HTTP source URLs against an allow-list scheme (`rtsp`, `http`, `https`), limit concurrent sessions per client (for example 2), add session timeouts, and stop the camera and threads when a client disconnects.

## 7. Code quality rules

- Full type hints with `mypy --strict` on `tracker/core`. TypeScript strict with no `any`.
- No OpenCV drawing inside analyzers and no business logic inside FastAPI routes.
- All thresholds, colours, line and zone coordinates, and model names live in `configs/default.yaml`.
- Use structured logging (FPS, detections per frame, active tracks). Never use `print`.
- Shut down gracefully: release the camera on Ctrl+C or session delete, with no zombie threads.

## 8. Testing

- Unit tests for line-crossing math (a track crossing in each direction, a track touching the line without crossing, IDs counted only once), the point-in-polygon zone logic, adapters (fake ultralytics output → `Detection`), and the `EventBus`.
- A pipeline test with a `FakeSource` (3 synthetic frames), a `FakeDetector` and a real tracker, checking that IDs persist.
- An API smoke test for session create and delete.
- Tests must **not** need a webcam or download the model. Mock them.

## 9. Demo assets

- Include `scripts/download_sample.sh`, which fetches a short, free-licensed street or people video.
- Record a 30–60 s demo GIF or video for the README and LinkedIn, showing IDs, trails and live counters.

## 10. Phases (build in this order)

1. **Scaffold**: tooling, config loading, CI, domain dataclasses + interfaces.
2. **Video source + YOLO detector + renderer**, giving a CLI window with boxes.
3. **Deep SORT tracker** with IDs, colours and trails, plus FPS.
4. **Line counter + EventBus + CSV logger**, with tests.
5. **FastAPI web mode**: sessions, MJPEG stream, WebSocket stats.
6. **React dashboard**.
7. **Alternative tracker (SORT/ByteTrack)**, zone dwell, and polish.
8. **README, demo, Docker, deployment** (Hugging Face Spaces, or a recorded demo if hosting a webcam app is impractical).

## 11. Definition of done

- `make run-cli src=samples/demo.mp4` (Docker) produces an annotated video with boxes, labels, persistent IDs, trails, FPS and line counts.
- `make up` (Docker only) gives a working web dashboard with a live stream and counters.
- CI is green.
- The README includes: a demo GIF, a Mermaid pipeline diagram, the design patterns and SOLID choices, a benchmark table (FPS on CPU for yolo26n vs yolo11n, and Deep SORT vs SORT), setup steps, config reference, and "How to add a new detector / tracker / analyzer".
