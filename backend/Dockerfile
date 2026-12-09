# syntax=docker/dockerfile:1.7
# Multi-stage image. The `dev` target is used by docker-compose.yml; the slim
# `prod` target (no dev tools, baked-in dependencies) is added with deployment.

ARG PYTHON_IMAGE=python:3.14-slim

FROM ghcr.io/astral-sh/uv:0.13.13 AS uv

# ------------------------------------------------------------------ base
FROM ${PYTHON_IMAGE} AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_CACHE_DIR=/home/app/.cache/uv \
    YOLO_CONFIG_DIR=/home/app/.cache/models/ultralytics \
    YOLO_AUTOINSTALL=false \
    YOLO_VERBOSE=false \
    TORCH_HOME=/home/app/.cache/models/torch \
    TRACKER_MODELS_DIR=/home/app/.cache/models \
    TRACKER_WEB_UPLOAD_DIR=/data/uploads \
    PATH="/opt/venv/bin:${PATH}"

COPY --from=uv /uv /uvx /usr/local/bin/

# Unprivileged user; the venv and cache folders are pre-created with the right
# owner so named volumes mounted there inherit it.
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --create-home --home-dir /home/app app \
 && install -d -o app -g app /app /opt/venv /home/app/.cache \
      /home/app/.cache/uv /home/app/.cache/models /data /data/uploads

WORKDIR /app

# ------------------------------------------------------------------ dev
FROM base AS dev
USER app
# Source and dependencies are mounted at runtime (see docker-compose.yml).
CMD ["bash"]
