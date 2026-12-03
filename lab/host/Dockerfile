# Obraz hostów H1–H4: nadawca/odbiorca wideo (VLC), ruch tła (iperf3), przechwyt (tcpdump)
FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        iproute2 iputils-ping iptables ethtool procps psmisc \
        iperf3 tcpdump tshark socat \
        vlc-bin vlc-plugin-base \
        ffmpeg python3 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    # VLC nie uruchamia się jako root, więc dostaje własnego użytkownika
    && useradd -m -s /bin/bash vlc

COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
