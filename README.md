# Real-time Object Detection & Tracking

Detects objects with a pre-trained YOLO model, tracks them across frames with
persistent IDs (Deep SORT), and analyses them (line-crossing counts, zone dwell
time). Runs on a laptop CPU, entirely in Docker.

> Work in progress. The full README (demo, architecture diagram, benchmarks,
> configuration reference) arrives in the final phase.

## Requirements

Docker Desktop and Git. Nothing else is installed on your machine.

## Quick start

```bash
cp .env.example .env
make build
make test
```

On Windows PowerShell, use `./tasks.ps1 <task>` instead of `make <task>`
(for example `./tasks.ps1 test`).

## Commands

| Command | What it does |
|---|---|
| `make download-sample` | Fetch the free-licensed demo video (CC BY 4.0) |
| `make run-cli src=samples/demo.mp4` | Annotate a video; result saved to `outputs/` |
| `make up` / `make down` | Start / stop the API (http://localhost:8000, docs at `/api/docs`) |
| `make logs` | Follow logs |
| `make test` | Run the test suite |
| `make lint` | Lint and check formatting |
| `make typecheck` | Strict type checking |
| `make format` | Auto-format code |
| `make check` | All pre-commit checks (lint, types, tests) |
| `make audit` | Scan dependencies for known vulnerabilities |
| `make shell-backend` | Shell inside the backend container |
| `make add-py pkg=<name>` | Add a Python dependency (updates `uv.lock`) |

## Web API (`/api/v1`)

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Liveness, model loaded, device |
| GET | `/ready` | 200 once the model is loaded, 503 before |
| POST | `/uploads` | Upload a video as the raw body (`Content-Type: video/mp4`, max 200 MB) |
| POST | `/sessions` | Start a session: `{"source": {"kind": "demo" \| "upload" \| "stream" \| "browser"}, "classes", "confidence"}` |
| GET | `/sessions/{id}` | Session status |
| GET | `/sessions/{id}/stream` | Annotated video (MJPEG, usable as an `<img>` source) |
| WS | `/sessions/{id}/ws` | Live stats every 0.5 s and events; browser sessions send JPEG frames here |
| GET | `/sessions/{id}/events.csv` | Download events |
| DELETE | `/sessions/{id}` | Stop and release resources |

Errors always look like `{"error": {"code", "message", "request_id"}}`.

## Configuration

Pipeline settings live in [`backend/configs/default.yaml`](backend/configs/default.yaml).
Any value can be overridden with an environment variable such as
`TRACKER_DETECTOR__CONFIDENCE=0.5`. Web-mode limits and policies use
`TRACKER_WEB_*` variables (see [`.env.example`](.env.example)). Invalid values
stop the app at startup with a clear message.

## Architecture decisions

See [`docs/adr/`](docs/adr/).
