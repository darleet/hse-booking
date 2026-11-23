FROM python:3.13-slim

WORKDIR /srv/booking
COPY --from=ghcr.io/astral-sh/uv:0.13.4 /uv /usr/local/bin/uv
ENV UV_CONCURRENT_DOWNLOADS=3 \
    PATH="/srv/booking/.venv/bin:$PATH"

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project --link-mode=copy

COPY app ./app
COPY alembic.ini .
COPY alembic ./alembic
CMD ["alembic", "upgrade", "head"]
