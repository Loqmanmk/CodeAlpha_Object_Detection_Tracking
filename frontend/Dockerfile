# syntax=docker/dockerfile:1.7
# Multi-stage image. `dev` runs the Vite dev server (docker-compose.yml);
# the production build served by Nginx is added with deployment.

ARG NODE_IMAGE=node:26-alpine

FROM ${NODE_IMAGE} AS base
ENV PNPM_HOME=/home/node/.local/share/pnpm \
    CI=true
# Node 25+ no longer ships Corepack, so pnpm is installed (pinned) with npm.
# pnpm keeps its store inside node_modules (a named volume), next to the packages.
RUN npm install --global pnpm@12.28.0 \
 && npm cache clean --force \
 && install -d -o node -g node /app /app/node_modules
WORKDIR /app
USER node

# ------------------------------------------------------------------ dev
FROM base AS dev
EXPOSE 5173
CMD ["pnpm", "dev"]
