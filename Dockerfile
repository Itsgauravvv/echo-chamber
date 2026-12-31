# syntax=docker/dockerfile:1
# Two images: `site`, the website with its stored demo, and `api`, the lab. See docs/deploy.md.

# ---------------------------------------------------------------- the website
FROM node:22-slim AS website
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY scenarios /app/scenarios
COPY frontend ./
# Where the site looks for a lab. It only looks when it is opened on localhost.
ARG VITE_API=http://127.0.0.1:8000
RUN npm run build

FROM nginxinc/nginx-unprivileged:stable-alpine AS site
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=website /app/frontend/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-interval=1s --start-period=20s \
    CMD wget -q --spider http://127.0.0.1:8080/ || exit 1

# ---------------------------------------------------------------- the lab
FROM ghcr.io/astral-sh/uv:0.10.10 AS uv

FROM python:3.12-slim AS packages
COPY --from=uv /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/src ./src
RUN uv sync --frozen --no-dev

FROM python:3.12-slim AS api
# The same folders as in the repository, because the code finds its data relative to itself.
COPY --from=packages /app/backend /app/backend
COPY scenarios /app/scenarios
COPY experiments /app/experiments
ENV PATH=/app/backend/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --system --uid 10001 flinch && install -d -o flinch /app/data
USER flinch
WORKDIR /app/backend
VOLUME /app/data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-interval=1s --start-period=30s \
    CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://localhost:8000/health', timeout=4)"]
# Refuses to start unless DEMO_MODE=true, or compose.yaml says the port is not open to others.
CMD ["python", "-m", "sylab.api", "--host", "0.0.0.0"]
