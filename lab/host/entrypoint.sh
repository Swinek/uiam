#!/bin/sh
# Ustawia trasy przez VyOS (ROUTER_IP) do pozostałych podsieci laboratorium,
# wyłącza offloady (GRO/GSO/TSO), żeby kształtowanie ruchu i przechwyty były dokładne,
# i czeka na polecenia (wszystko uruchamia orkiestrator przez `docker exec`).
set -e
for net in ${LAB_NETS}; do
    ip route replace "$net" via "${ROUTER_IP}"
done
for dev in $(ls /sys/class/net | grep -v '^lo$'); do
    ethtool -K "$dev" gro off gso off tso off >/dev/null 2>&1 || true
done
exec sleep infinity
