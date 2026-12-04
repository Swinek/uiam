"""Pokaz na żywo: wideo z H1 płynie przez VyOS do H2, a H2 przekazuje odebrany strumień do Windows,
gdzie ogląda się go w ffplay. Enter przełącza scenariusz bez przerywania transmisji.

    py demo.py F100 G100        # przeciążenie bez QoS <-> z QoS (najlepsze na pokaz)
    py demo.py A B2 C5 D3       # dowolne warianty po kolei
    py demo.py --lista          # lista wariantów

Na ekranie co sekundę: statystyki kolejek na interfejsie wyjściowym VyOS (wysłane, odrzucone, w kolejce).
Ctrl+C kończy pokaz i przywraca router do stanu bez QoS.
"""
import argparse
import queue
import re
import subprocess
import sys
import threading
import time

import lab
from lab import dx, sh, log
from scenariusze import VARIANTS

VIEW_PORT = 5006   # port na Windows, na którym ffplay odbiera strumień przekazany z H2


def start_stream(film="video_tx.ts"):
    """film: nazwa pliku w lab/media (w kontenerze /media)."""
    # H2: odbiornik RTP jak w pomiarach (VLC). Bufor RTP układa pakiety z powrotem po numerach sekwencyjnych - netem
    # z jitterem 10 ms przestawia kolejność pakietów (odstęp między nimi ~2,6 ms), a bez tego ffplay dostawał
    # pomieszany strumień i obraz się zacinał, choć w pomiarach C2 daje VMAF 99,5. Odebrany strumień idzie dalej do
    # Windows (Docker Desktop: host.docker.internal) jako zwykły MPEG-TS po UDP.
    # --demux=dump jak w pomiarach: strumień idzie dalej bajt w bajt, razem z uszkodzeniami. Przepakowanie przez
    # --sout po cichu wyrzucało uszkodzone klatki i utrata pakietów (B) prawie nie była widoczna w oknie.
    # Całość jako użytkownik vlc: potok utworzony przez roota jest dla VLC niedostępny do zapisu i nic nie wychodziło.
    dx("h2", "runuser", "-u", "vlc", "--", "sh", "-c",
       f"cvlc -q -I dummy rtp://@:{lab.VIDEO_PORT} --demux=dump --demuxdump-file=/dev/stdout"
       f" | socat -u -b 1316 STDIN UDP-SENDTO:host.docker.internal:{VIEW_PORT}", detach=True)
    # H1: materiał w pętli. ffmpeg -stream_loop, a nie VLC --loop: VLC przy każdym zapętleniu (co 19 s) cofa znaczniki
    # czasu do zera i ffplay po takim skoku potrafi zawiesić obraz; ffmpeg przesuwa je i strumień jest ciągły.
    # RTP (MPEG-TS w RTP, jak w pomiarach) wysyłane przez udp:// z bitrate=6M: równomierne wysyłanie jak w VLC; bez
    # tego ffmpeg wypuszcza klatkę kluczową jedną paczką pakietów, która przepełnia kolejkę 100 pakietów w routerze
    # i wideo traci pakiety nawet w klasie priorytetowej (G). pkt_size 1328 = 12 B nagłówka RTP + 7 pakietów TS.
    dx("h1", "ffmpeg", "-hide_banner", "-loglevel", "error", "-re", "-stream_loop", "-1", "-i", f"/media/{film}",
       "-c", "copy", "-f", "rtp_mpegts",
       f"udp://{lab.H2_IP}:{lab.VIDEO_PORT}?pkt_size=1328&bitrate=6000000&burst_bits=100000", detach=True)


def start_viewer(title):
    ffplay = __import__("analiza").find_tool("ffplay")
    # Bez flag niskiego opóźnienia (nobuffer, discardcorrupt, low_delay, framedrop): zmieniały obraz - odrzucały
    # uszkodzone pakiety i spóźnione klatki, więc na żywo wyglądało inaczej niż odebrane.ts z pomiarów.
    # Teraz ffplay dekoduje i wyświetla strumień tak samo jak przy odtwarzaniu tego pliku.
    return subprocess.Popen([ffplay, "-hide_banner", "-loglevel", "fatal", "-window_title", title,
                             "-x", "960", "-y", "540", f"udp://0.0.0.0:{VIEW_PORT}?overrun_nonfatal=1&fifo_size=50000"])


LEAF_NAMES = {"1:a": "wideo (EF)", "1:b": "tło", "1:1": "wspólna FIFO"}


def queue_stats():
    """Statystyki kolejek na eth1 VyOS: dla HTB - kolejki-liście (wideo/tło), dla netem/TBF - kolejka główna."""
    out = sh("vyos", "tc -s qdisc show dev eth1", check=False)
    rows = []
    for block in re.split(r"\n(?=qdisc )", out.strip()):
        head = block.splitlines()[0].split()
        m = re.search(r"Sent (\d+) bytes (\d+) pkt \(dropped (\d+)", block)
        b = re.search(r"backlog (\S+) (\d+)p", block)
        if not m or head[1] == "noqueue":
            continue
        parent = head[head.index("parent") + 1] if "parent" in head else None
        if head[1] == "htb":
            continue                      # liczniki są w kolejkach-liściach
        name = LEAF_NAMES.get(parent, head[1]) if head[1] == "pfifo" else head[1]
        rows.append((name, int(m.group(2)), int(m.group(3)), b.group(2) if b else "0"))
    return rows


def apply(name):
    v = VARIANTS[name]
    sh("h3", "pkill -x iperf3; true", check=False)
    sh("h4", "pkill -x iperf3; true", check=False)
    sh("h2", "pkill -x iperf3; true", check=False)
    t = time.time()
    lab.apply_variant(name)
    if v.get("load"):
        lab.start_background(v["load"], duration=3600)
    log(f">>> {name}: {v['opis']}  (przełączenie {time.time() - t:.1f} s)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("warianty", nargs="*", default=["F100", "G100"])
    ap.add_argument("--lista", action="store_true")
    ap.add_argument("--auto", type=float, default=0, help="zmieniaj scenariusz automatycznie co tyle sekund")
    ap.add_argument("--czas", type=float, default=0, help="zakończ pokaz po tylu sekundach (0 = do Ctrl+C)")
    ap.add_argument("--bez-okna", action="store_true", help="nie otwieraj ffplay (np. własny odtwarzacz na porcie 5006)")
    a = ap.parse_args()
    if a.lista:
        for k, v in VARIANTS.items():
            print(f"{k:6} {v['opis']}")
        return
    for w in a.warianty:
        if w not in VARIANTS:
            raise SystemExit(f"Nieznany wariant {w} (py demo.py --lista)")
    lab.setup()
    lab.stop_processes()
    keys = queue.Queue()
    threading.Thread(target=lambda: [keys.put(1) for _ in iter(sys.stdin.readline, "")], daemon=True).start()
    i = 0
    apply(a.warianty[i])
    start_stream()
    viewer = None if a.bez_okna else start_viewer("Odbiorca H2 (przez VyOS)")
    t_start = t_switch = time.time()
    print("Enter = następny scenariusz, Ctrl+C = koniec. Okno ffplay pokazuje obraz odebrany przez H2.")
    prev = {}
    try:
        while not (a.czas and time.time() - t_start > a.czas):
            try:
                if a.auto and time.time() - t_switch >= a.auto:
                    t_switch = time.time()
                    raise KeyError
                keys.get(timeout=1)
                i = (i + 1) % len(a.warianty)
                apply(a.warianty[i])
                prev = {}
                continue
            except KeyError:
                i = (i + 1) % len(a.warianty)
                apply(a.warianty[i])
                t_switch = time.time()
                prev = {}
                continue
            except queue.Empty:
                pass
            line = []
            for name, pkts, drop, backlog in queue_stats():
                dp, dd = pkts - prev.get(name, (pkts, drop))[0], drop - prev.get(name, (pkts, drop))[1]
                prev[name] = (pkts, drop)
                line.append(f"{name}: {dp:4d} pkt/s, odrzucone {dd:3d}/s, w kolejce {backlog}")
            print(f"[{a.warianty[i]}] " + (" | ".join(line) or "brak kolejki (bez ograniczeń)"), flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        if viewer:
            viewer.terminate()
        lab.stop_processes()
        lab.apply_variant("A")
        log("Pokaz zakończony, router bez QoS.")


if __name__ == "__main__":
    main()
