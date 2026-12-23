# Production web server: Caddy with the built dashboard baked in.
# Debian (glibc), not Alpine: the TypeScript compiler ships glibc-only Linux binaries.
FROM node:22-bookworm-slim AS build
WORKDIR /app
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci
COPY dashboard/ .
# The API is served by the same Caddy at /api, so the browser calls the same origin.
ARG VITE_TELEGRAM_BOT=nexor_flood_alert_bot
ENV VITE_API_URL=/api VITE_TELEGRAM_BOT=$VITE_TELEGRAM_BOT
RUN npm run build

FROM caddy:2.8-alpine
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
