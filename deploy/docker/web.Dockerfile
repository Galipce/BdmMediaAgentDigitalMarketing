# Spec 0021 / ADR 0013: the panel (Next.js). Built in CI, never on the server. No secret is needed
# to build or run it: the browser talks to the API through Next's rewrites (API_URL).
FROM node:24-bookworm-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
COPY apps/web/package.json apps/web/
COPY packages/shared/package.json packages/shared/
RUN npm ci --no-audit --no-fund
COPY packages/shared packages/shared
COPY apps/web apps/web
ENV NEXT_TELEMETRY_DISABLED=1 API_URL=http://api:8000
RUN npm run build -w @bdm/web && npm prune --omit=dev --no-audit --no-fund

FROM node:24-bookworm-slim
LABEL org.bdm.app=bdm
ARG APP_VERSION=dev
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 API_URL=http://api:8000 APP_VERSION=$APP_VERSION
WORKDIR /app/apps/web
COPY --from=build --chown=node:node /app /app
USER node
EXPOSE 3000
CMD ["node", "/app/node_modules/next/dist/bin/next", "start", "-p", "3000", "-H", "0.0.0.0"]
