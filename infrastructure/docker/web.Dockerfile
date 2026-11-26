FROM node:22-alpine AS build
WORKDIR /src
COPY package.json package-lock.json* ./
COPY apps/web/package.json apps/web/
COPY packages packages
COPY services/mcp/package.json services/mcp/package.json
RUN npm install
COPY apps/web apps/web
RUN npm run build -w @eshvyn/web

FROM nginx:1.27-alpine
COPY infrastructure/docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/apps/web/dist /usr/share/nginx/html
