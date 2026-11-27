FROM node:22-bookworm-slim AS build
WORKDIR /src
COPY package.json package-lock.json ./
# В node:22-alpine команда npm ci внутри Docker часто уже после установки
# пакетов падает с «Exit handler never called» и кодом 1. Образ на Debian
# этого сбоя не даёт. Если npm всё же выйдет с ошибкой, а каталог пакетов
# собран, сборка продолжается.
RUN set -eu; \
    ok=0; \
    i=1; \
    while [ "$i" -le 3 ]; do \
      if npm ci --no-audit --no-fund; then \
        ok=1; \
        break; \
      fi; \
      if [ -d node_modules/react ] && [ -d node_modules/vite ] && [ -d node_modules/echarts ]; then \
        echo "npm ci exited after the packages were installed"; \
        ok=1; \
        break; \
      fi; \
      echo "npm ci failed, attempt ${i}"; \
      rm -rf node_modules; \
      i=$((i + 1)); \
    done; \
    test "$ok" = 1
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
