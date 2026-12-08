# ADR 0003: Docker-only development and pinned tooling

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The development machine has only Docker Desktop, Git and an editor. No
Python, Node or package manager may be installed locally. Builds must be
reproducible.

## Decision

- Every task (servers, tests, linters, dependency changes) runs in containers,
  wrapped by `make` targets and an equivalent `tasks.ps1` for PowerShell.
- Python dependencies are managed with **uv** (`pyproject.toml` + `uv.lock`);
  the virtualenv and caches live in **named volumes**, source is bind-mounted.
- Base images and tools are pinned (`python:3.14-slim`, `uv:0.13.13`).
- OpenCV is the **headless** build inside containers (no GUI libraries); the
  live `cv2.imshow` window is only available when running outside Docker.
- PyTorch is installed from the **CPU wheel index** by default to keep images
  small; GPU support is opt-in.
- `make check` runs the same checks as the pre-commit hooks inside a container,
  so pre-commit is not required on the host.

## Consequences

- First run downloads images and dependencies once; later runs reuse volumes.
- Adding a dependency must go through `make add-py pkg=...`, which updates the
  lockfile in the repository.
