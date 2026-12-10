# One container: the API, which also serves the built web app.
#   docker build -t rehearse .
#   docker run -p 8000:8000 -e DATABASE_URL=... -e REHEARSE_SECRET_KEY=... rehearse
# Every start runs the migrations, then imports the question bank. Both do nothing when
# there is nothing new; a wrong question file stops the start, so the old version stays up.

FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    REHEARSE_ENV=production \
    REHEARSE_STATIC_DIR=/app/static \
    REHEARSE_CONTENT_DIR=/app/content
WORKDIR /app
# The Phase 0 package: the app marks with exactly the marker that Phase 0 measured.
COPY pyproject.toml README.md /phase0/
COPY src /phase0/src
COPY backend/pyproject.toml backend/alembic.ini ./
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY courses ./content/courses
COPY questions ./content/questions
RUN pip install --no-cache-dir /phase0 . && useradd --create-home app
COPY --from=web /web/dist ./static
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/api/health')"
CMD ["sh", "-c", "alembic upgrade head && python -m app.rehearsal.importer && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
