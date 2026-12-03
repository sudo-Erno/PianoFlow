# Imagen única para api y worker (mismo código, distinto comando). POC / desarrollo.
FROM ghcr.io/astral-sh/uv:0.5.11@sha256:0ac957607303916420297a4c9c213bb33fbd3c888f9cd7f4f7273596ebf42b85 AS uv

FROM python:3.12.8-slim-bookworm@sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0 AS builder
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.12.8-slim-bookworm@sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
RUN groupadd --system --gid 10001 pianoflow \
 && useradd --system --uid 10001 --gid pianoflow --home-dir /app --shell /usr/sbin/nologin pianoflow \
 && mkdir -p /data/storage /data/tmp && chown pianoflow:pianoflow /data/storage /data/tmp
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY . /app
# Recetas de ejemplo (ficticias) para el seed; compose las monta/copia en PIANOFLOW_RECIPES_DIR.
USER pianoflow
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
