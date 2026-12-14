# syntax=docker/dockerfile:1
# Web UI: built with Node, served by unprivileged nginx. Build context: repo root.

ARG NODE_VERSION=24

FROM node:${NODE_VERSION}-alpine AS deps
WORKDIR /app
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM deps AS build
COPY apps/web/ ./
RUN npm run build

# Type check, lint, format check and unit tests: docker compose run --rm test-web
FROM build AS test
USER node
CMD ["npm", "run", "check"]

# Vite dev server with hot reload (compose.dev.yaml)
FROM deps AS dev
COPY apps/web/ ./
USER node
EXPOSE 3000
CMD ["npm", "run", "dev"]

FROM nginxinc/nginx-unprivileged:stable-alpine AS runtime
COPY infra/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 3000
