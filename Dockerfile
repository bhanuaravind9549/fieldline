# Single-container Fieldline: Next.js serves the console on $PORT and proxies /api to the
# FastAPI service on 127.0.0.1:8000 inside the same container. One URL, no CORS.

FROM node:22-slim AS web
WORKDIR /web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci
COPY apps/web/ ./
ENV FIELDLINE_API_URL=http://127.0.0.1:8000 \
    NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY --from=web /usr/local/bin/node /usr/local/bin/node
WORKDIR /app
COPY apps/api/requirements.txt api/requirements.txt
RUN pip install --no-cache-dir -r api/requirements.txt
COPY apps/api/fieldline api/fieldline
COPY --from=web /web/.next/standalone web/
COPY --from=web /web/.next/static web/.next/static
COPY deploy/start.sh /app/start.sh
RUN sed -i 's/\r$//' /app/start.sh && chmod +x /app/start.sh && mkdir -p /app/data

ENV PYTHONPATH=/app/api \
    FIELDLINE_ENV=production \
    FIELDLINE_DATABASE_URL=sqlite:////app/data/fieldline.db \
    FIELDLINE_COOKIE_SECURE=true \
    FIELDLINE_LLM=tools_only \
    TZ=America/Chicago \
    NODE_ENV=production \
    PORT=3000
EXPOSE 3000
CMD ["/app/start.sh"]
