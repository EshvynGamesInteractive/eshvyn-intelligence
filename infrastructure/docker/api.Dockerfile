FROM node:22-bookworm-slim AS play-deps
WORKDIR /app
COPY package.json package-lock.json ./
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
ENV PYTHONPATH=/app/services/api:/app/services/collectors:/app/services/estimation:/app/services
WORKDIR /app
CMD ["sh", "-c", "alembic upgrade head && cd services/api && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
