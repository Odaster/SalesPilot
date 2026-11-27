# Готовый интерфейс копируется в nginx.
# На Windows Docker команда npm ci в образе Node обрывается
# («Exit handler never called»), и tsc в контейнер не попадает.
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY dist /usr/share/nginx/html
