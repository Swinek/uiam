"""Wspólne funkcje sterowania laboratorium (używane przez pomiary.py i demo.py)."""
import json
import pathlib
import subprocess
import sys
import time

from scenariusze import VARIANTS, background_mbps

LAB = pathlib.Path(__file__).resolve().parent
HOSTS = ["h1", "h2", "h3", "h4"]
TC_MODULES = ("sch_netem sch_htb sch_tbf sch_prio sch_fq_codel sch_ingress sch_sfq sch_drr "
              "cls_u32 cls_flower cls_fw cls_basic act_police act_mirred act_skbedit ifb").split()
VIDEO_PORT = 5004
H2_IP = "10.10.2.10"


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def dx(container, *cmd, check=True, detach=False, user=None, timeout=120):
    """docker exec; zwraca stdout. cmd jako lista argumentów (bez powłoki Windows)."""
    args = ["docker", "exec"] + (["-d"] if detach else []) + (["-u", user] if user else []) + [container, *cmd]
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(args)}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def sh(container, script, **kw):
    return dx(container, "sh", "-c", script, **kw)


def vyos_conf(name):
    """Wczytuje plik vyos/conf/<name> w jednej sesji configure + commit."""
    for _ in range(30):  # zaraz po starcie VyOS może jeszcze kończyć własny commit konfiguracji startowej
        out = dx("vyos", "su", "vyos", "-c", f"vbash /lab-vyos/vyos-cfg.sh /lab-vyos/conf/{name}", check=False)
        if "temporarily locked" not in out:
            break
        time.sleep(3)
    if "BLAD" in out or "Commit failed" in out or "temporarily locked" in out:
        raise RuntimeError(f"VyOS: błąd konfiguracji {name}:\n{out}")
    return out


def vyos_show(cmd):
    return dx("vyos", "su", "vyos", "-c", f"/opt/vyatta/bin/vyatta-op-cmd-wrapper {cmd}", check=False)


def compose(*args):
    subprocess.run(["docker", "compose", *args], cwd=LAB, check=True)


def setup():
    """Uruchamia topologię (jeśli trzeba) i doprowadza ją do znanego stanu wyjściowego."""
    running = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True, text=True).stdout.split()
    if not all(c in running for c in ["vyos", *HOSTS]):
        log("Uruchamiam kontenery (docker compose up)...")
        compose("up", "-d")
    for _ in range(60):  # VyOS wczytuje konfigurację ~10-20 s po starcie
        if subprocess.run(["docker", "exec", "vyos", "id", "vyos"], capture_output=True).returncode == 0 and \
                dx("vyos", "systemctl", "is-active", "vyos-router", check=False).strip() == "active":
            break
        time.sleep(2)
    else:
        raise SystemExit("VyOS nie wystartował w 120 s (docker logs vyos)")
    # moduły jądra dla tc - jądro jest wspólne (WSL2), VyOS ma dostęp do /lib/modules
    dx("vyos", "modprobe", "-a", *TC_MODULES, check=False)
    vyos_conf("base.conf")
    vyos_conf("reset.conf")
    sh("vyos", "for d in eth0 eth1 eth2; do ethtool -K $d gro off gso off tso off 2>/dev/null; done; "
               "tc qdisc del dev eth1 root 2>/dev/null; true")
    # znakowanie wideo jako EF (DSCP 46) na nadawcy - router w G kieruje je do kolejki priorytetowej
    sh("h1", f"iptables -t mangle -C OUTPUT -p udp --dport {VIDEO_PORT} -j DSCP --set-dscp 46 2>/dev/null || "
             f"iptables -t mangle -A OUTPUT -p udp --dport {VIDEO_PORT} -j DSCP --set-dscp 46")
    for h in HOSTS:
        sh(h, f"ping -c1 -W2 {H2_IP if h != 'h2' else '10.10.1.10'} >/dev/null", check=True)
    log("Laboratorium gotowe (VyOS + H1-H4, trasy przez router, DSCP EF na H1).")


def stop_processes():
    for h in HOSTS:
        sh(h, "pkill -x vlc; pkill -x ffmpeg; pkill -x iperf3; pkill -x tcpdump; pkill -x socat; true", check=False)
    sh("vyos", "pkill -x tcpdump; true", check=False)


def apply_variant(name):
    """Reset do stanu zerowego, potem ustawienie wariantu. Zwraca opis zastosowanej konfiguracji."""
    v = VARIANTS[name]
    sh("vyos", "tc qdisc del dev eth1 root 2>/dev/null; true")
    # pliki F.conf/G.conf zaczynają się od "delete qos", więc reset i nowa konfiguracja idą w jednym commicie
    vyos_conf(v["vyos"] if v.get("vyos") else "reset.conf")
    if v.get("vyos") and "htb" not in sh("vyos", "tc qdisc show dev eth1"):
        # Ten sam plik co poprzednio (np. F070 -> F120): VyOS nie widzi zmiany i nie odtwarza kolejki, którą
        # właśnie skasował tc. Wtedy osobny reset QoS i ponowne wczytanie.
        vyos_conf("reset.conf")
        vyos_conf(v["vyos"])
        if "htb" not in sh("vyos", "tc qdisc show dev eth1"):
            raise RuntimeError(f"VyOS: po wczytaniu {v['vyos']} brak kolejki QoS na eth1")
    for cmd in v.get("tc", []):
        dx("vyos", "tc", *cmd.split())
    return {"tc": v.get("tc", []), "vyos": v.get("vyos")}


def start_background(load, duration, outdir=None):
    """Ruch tła UDP z H3 i H4 do H2 (po połowie), łącznie tyle, by łącze miało zadane obciążenie."""
    total = background_mbps(load)
    for i, h in enumerate(["h3", "h4"]):
        port = 5301 + i
        logopt = f"-J --logfile {outdir}/iperf_{h}.json" if outdir else ""
        sh("h2", f"iperf3 -s -1 -D -p {port}")
        time.sleep(0.3)
        dx(h, "sh", "-c", f"iperf3 -c {H2_IP} -p {port} -u -b {total / 2:.3f}M -l 1316 -t {duration} {logopt}",
           detach=True)
    return total


def cpu_snapshot():
    """Łączny czas CPU całej maszyny WSL (z /proc/stat) - do wyliczenia obciążenia w trakcie pomiaru."""
    f = [int(x) for x in sh("vyos", "head -1 /proc/stat").split()[1:]]
    idle = f[3] + f[4]
    return sum(f), idle


def cpu_busy_pct(a, b):
    tot, idle = b[0] - a[0], b[1] - a[1]
    return round(100 * (1 - idle / tot), 1) if tot else None


def write_json(path, data):
    pathlib.Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    setup() if sys.argv[1:] == ["setup"] else print("użycie: py lab.py setup")
