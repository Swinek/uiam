# Obraz VyOS dla laboratorium, budowany automatycznie z oficjalnego ISO (nightly rolling).
# docker compose up -d zbuduje go sam, jeśli obrazu vyos:rolling-20261203 jeszcze nie ma (pobiera ok. 650 MB, 5-10 min).
# Inna wersja VyOS: docker compose build --build-arg VYOS_ISO_URL=<adres ISO> vyos
FROM debian:bookworm-slim AS iso
ARG VYOS_ISO_URL=https://github.com/vyos/vyos-nightly-build/releases/download/2026.12.03-0022-rolling/vyos-2026.12.03-0022-rolling-generic-amd64.iso
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl squashfs-tools libarchive-tools \
 && rm -rf /var/lib/apt/lists/*
RUN curl -fL --retry 3 -o /tmp/vyos.iso "$VYOS_ISO_URL" \
 && cd /tmp && bsdtar -xf vyos.iso live/filesystem.squashfs \
 && unsquashfs -q -d /rootfs live/filesystem.squashfs \
 && rm -rf /tmp/vyos.iso /tmp/live

FROM scratch
COPY --from=iso /rootfs/ /
CMD ["/sbin/init"]
