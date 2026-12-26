FROM node:24.11.1-slim AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

ARG VITE_GRAFANA_URL=http://127.0.0.1:3000
ENV VITE_GRAFANA_URL=$VITE_GRAFANA_URL

COPY . .
RUN npm run build

FROM nginx:1.29.3-alpine AS runtime

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
