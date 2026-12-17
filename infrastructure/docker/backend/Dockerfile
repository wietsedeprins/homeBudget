# FinanceOS backend – multi-arch (arm64 op Apple Silicon, amd64 elders)
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
# PostgreSQL 17-client (pg_dump/pg_restore) voor de versleutelde back-ups; versie = server.
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-17 \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uv==0.11.32
WORKDIR /app

# Dependencies eerst (betere cache), exact volgens uv.lock
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . ./
RUN useradd --create-home --uid 10001 financeos \
    && mkdir -p /data/imports /data/backups \
    && chown financeos /data/imports /data/backups
USER financeos

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"

# Migraties uitvoeren, categorieën/terugkerende betalingen herberekenen, dan de API starten
CMD ["sh", "-c", "alembic upgrade head && (python -m app.cli process || echo \"Herberekening mislukt; de API start toch\") && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
