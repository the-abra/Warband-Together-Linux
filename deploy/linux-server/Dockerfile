# syntax=docker/dockerfile:1

FROM golang:1.24-bookworm AS builder
WORKDIR /src
COPY golauncher/go.mod ./
COPY golauncher/ ./
RUN CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -o /out/coop-server .

FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    WINEPREFIX=/data/wineprefix \
    WINEARCH=win64 \
    WINEDEBUG=-all \
    DISPLAY=:99 \
    SCENE_SLOTS=6 \
    COOP_STORAGE_DIR=/data/saves \
    COOP_ADMIN_ADDR=127.0.0.1:7289 \
    WSE2_VERSION=1.1.5.8

RUN dpkg --add-architecture i386 \
    && apt-get update -qq \
    && apt-get install -y --no-install-recommends \
      ca-certificates \
      curl \
      tar \
      unzip \
      wine \
      wine64 \
      winetricks \
      xvfb \
      procps \
      cabextract \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/warband-together
COPY --from=builder /out/coop-server /usr/local/bin/coop-server
COPY config/version.json /opt/warband-together/config/version.json
COPY module_files/ /opt/warband-together/module_files/
COPY deploy/linux-server/entrypoint.sh /opt/warband-together/entrypoint.sh
COPY deploy/linux-server/backup.sh /opt/warband-together/backup.sh
RUN chmod +x /opt/warband-together/entrypoint.sh /opt/warband-together/backup.sh \
    && mkdir -p /data/native /data/saves /data/config /data/wse2-cache /data/wineprefix /data/backups

VOLUME ["/data/native", "/data/saves", "/data/config", "/data/wse2-cache", "/data/wineprefix", "/data/backups"]

EXPOSE 7240/udp
EXPOSE 7241-7263/udp
EXPOSE 7290/udp

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD curl -fsS "http://${COOP_ADMIN_ADDR}/healthz" || exit 1

ENTRYPOINT ["/opt/warband-together/entrypoint.sh"]
