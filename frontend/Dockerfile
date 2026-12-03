FROM node:20.18-alpine@sha256:053c1d99e608fe9fa0db6821edd84276277c0a663cd181f4a3e59ee20f5f07ea AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Solo POC: usuario de desarrollo embebido en el build (ADR-0005). Vacío en builds no-dev.
ARG VITE_DEV_USER=
ARG VITE_DEV_AUTH=false
ENV VITE_DEV_USER=$VITE_DEV_USER \
    VITE_DEV_AUTH=$VITE_DEV_AUTH
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine@sha256:65e3e85dbaed8ba248841d9d58a899b6197106c23cb0ff1a132b7bfe0547e4c0
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
EXPOSE 8080
