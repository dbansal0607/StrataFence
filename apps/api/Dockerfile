FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir uv==0.11.14 \
    && groupadd --gid 1000 stratafence \
    && useradd --uid 1000 --gid 1000 --create-home stratafence

COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --frozen --no-dev

COPY apps/api/app ./app
RUN mkdir -p /app/data && chown -R stratafence:stratafence /app

USER stratafence

ENV PATH="/app/.venv/bin:$PATH" \
    STRATAFENCE_DATABASE_URL="sqlite:////app/data/stratafence.db"

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --retries=5 \
  CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/ready')" || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
