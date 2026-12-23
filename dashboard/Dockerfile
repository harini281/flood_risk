# Build the dashboard, then serve the static files with nginx.
# Debian (glibc), not Alpine: the TypeScript compiler ships glibc-only Linux binaries.
FROM node:22-bookworm-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Baked into the build: the API address the browser calls, and the Telegram bot's username.
ARG VITE_API_URL=http://localhost:8000
ARG VITE_TELEGRAM_BOT=nexor_flood_alert_bot
ENV VITE_API_URL=$VITE_API_URL VITE_TELEGRAM_BOT=$VITE_TELEGRAM_BOT
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
