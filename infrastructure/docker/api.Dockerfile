FROM node:22-bookworm-slim AS play-deps
WORKDIR /app
COPY package.json package-lock.json ./
# Workspace manifests must exist for npm to validate the lockfile, even though only root deps are installed.
COPY apps/web/package.json apps/web/package.json
COPY packages/shared/package.json packages/shared/package.json
COPY packages/charts/package.json packages/charts/package.json
COPY packages/ui/package.json packages/ui/package.json
COPY packages/types/package.json packages/types/package.json
COPY services/mcp/package.json services/mcp/package.json
RUN npm ci --omit=dev --workspaces=false --ignore-scripts

FROM python:3.12-slim
WORKDIR /app
COPY --from=play-deps /usr/local/bin/node /usr/local/bin/node
COPY --from=play-deps /app/node_modules /app/node_modules
COPY services/api/requirements.txt /app/services/api/requirements.txt
RUN pip install --no-cache-dir -r services/api/requirements.txt
COPY services /app/services
COPY database /app/database
COPY alembic.ini FEATURE_MATRIX.json /app/
ENV PYTHONPATH=/app/services/api:/app/services/collectors:/app/services/estimation:/app/services/workers:/app/services
WORKDIR /app
# Postgres: migrate first. SQLite (e.g. Render disk): the API reconciles and stamps the schema itself on startup.
# PORT is set by hosts such as Render; docker-compose keeps 8000.
CMD ["sh", "-c", "case \"${ESHVYN_DATABASE_URL:-}\" in sqlite*) ;; *) alembic upgrade head ;; esac && cd services/api && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
