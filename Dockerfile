# Stufe 1: Freeciv-C-Server aus dem festgelegten Quellstand bauen
FROM debian:bookworm AS build
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git gcc g++ meson ninja-build pkg-config python3 patch gettext \
    libcurl4-openssl-dev libjansson-dev liblzma-dev libzstd-dev libbz2-dev zlib1g-dev \
    libicu-dev libsqlite3-dev libmagickwand-dev liblua5.4-dev
ARG FCW_COMMIT=c19ce060fadc99663f8aba3652ca94b07174467c
RUN git init -q /src && cd /src \
 && git fetch -q --depth 1 https://github.com/freeciv/freeciv-web.git ${FCW_COMMIT} \
 && git checkout -q FETCH_HEAD
RUN cd /src/freeciv && HOME=/out ./prepare_freeciv.sh && test -x build/freeciv-web

# Stufe 2: Laufzeit-Bibliotheken und Spielserver
FROM debian:bookworm-slim AS base
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-tornado libcurl4 libjansson4 liblzma5 libzstd1 libbz2-1.0 zlib1g \
    libicu72 libsqlite3-0 libmagickwand-6.q16-6 liblua5.4-0 \
 && rm -rf /var/lib/apt/lists/* && useradd -m -u 1000 -s /bin/bash player
COPY --from=build /src/freeciv/build/freeciv-web /usr/local/bin/freeciv-web

# Nur fuer GitHub Codespaces: arbeitet direkt im Repository-Ordner
FROM base AS codespace
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates curl procps \
 && rm -rf /var/lib/apt/lists/*

# Fertiges Image
FROM base
WORKDIR /app
COPY --chown=player . /app
RUN mkdir -p /app/saves /app/logs && chown player /app /app/saves /app/logs
USER player
EXPOSE 8080
CMD ["python3", "server.py"]
