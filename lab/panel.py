"""Panel pokazu na żywo w przeglądarce: obraz odebrany przez H2 i przyciski do przełączania scenariuszy.

    py panel.py                 # uruchamia laboratorium i otwiera http://localhost:8765
    py panel.py --port 8766     # inny port

H1 nadaje film w pętli przez VyOS do H2. H2 dekoduje dokładnie to, co dotarło przez router (ffmpeg w kontenerze),
a panel pokazuje ten obraz w przeglądarce. Kliknięcie scenariusza zmienia konfigurację routera (ok. 10 s).
Nie potrzeba ffplay ani zgody zapory Windows - obraz idzie przez `docker exec`, nie przez sieć.
Ctrl+C albo przycisk "Zakończ pokaz" przywraca router do stanu bez zakłóceń.
"""
import argparse
import csv
import http.server
import json
import os
import pathlib
import subprocess
import threading
import time
import urllib.parse
import webbrowser

import demo
import lab
from lab import dx, sh, log
from scenariusze import VARIANTS

HERE = pathlib.Path(__file__).resolve().parent
WYNIKI = HERE / "wyniki" / "seria1" / "podsumowanie.csv"

# Te same pary co w filmie porownanie_qos.mp4: po lewej obraz poprawny, po prawej zepsuty.
TESTY = [
    {"tytul": "Test 1: utrata pakietów", "warianty": ["A", "B1"]},
    {"tytul": "Test 2: opóźnienie i jitter", "warianty": ["C2", "C3"]},
    {"tytul": "Test 3: przepustowość łącza", "warianty": ["D2", "D3"]},
    {"tytul": "Test 4: przeciążenie łącza bez QoS", "warianty": ["F070", "F120"]},
    {"tytul": "Test 5: przeciążenie 120%, bez QoS kontra z QoS", "warianty": ["F120", "G120"]},
]

stan = {"wariant": None, "przelaczanie": False, "blad": None, "kolejki": []}
klatka = {"jpg": None, "nr": 0}
nowa_klatka = threading.Condition()
koniec = threading.Event()


def wczytaj_wyniki():
    """Średnie z serii pomiarowej (jeśli jest w repozytorium) - pokazywane obok obrazu na żywo."""
    if not WYNIKI.exists():
        return {}
    num = lambda s: float(s.replace(",", ".")) if s not in ("", "nan") else None
    out = {}
    for r in csv.DictReader(open(WYNIKI, encoding="utf-8-sig"), delimiter=";"):
        out[r["wariant"]] = {k: num(r[k]) for k in ("vmaf", "utrata_proc", "opoznienie_srednie_ms", "jitter_sredni_ms")}
    return out


# ---------------------------------------------------------------- wideo: H2 -> MJPEG -> przeglądarka
def czytnik_wideo():
    """ffmpeg w kontenerze H2 dekoduje strumień RTP z routera i oddaje klatki JPEG na stdout."""
    while not koniec.is_set():
        p = subprocess.Popen(
            ["docker", "exec", "h2", "ffmpeg", "-hide_banner", "-loglevel", "quiet", "-fflags", "nobuffer",
             "-flags", "low_delay", "-i", f"rtp://0.0.0.0:{lab.VIDEO_PORT}", "-an", "-vf", "scale=960:-2",
             "-c:v", "mjpeg", "-q:v", "5", "-f", "image2pipe", "pipe:1"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        buf = b""
        fd = p.stdout.fileno()
        while not koniec.is_set():
            chunk = os.read(fd, 1 << 16)
            if not chunk:
                break
            buf += chunk
            while True:
                a = buf.find(b"\xff\xd8")
                b = buf.find(b"\xff\xd9", a + 2) if a >= 0 else -1
                if b < 0:
                    break
                with nowa_klatka:
                    klatka["jpg"], klatka["nr"] = buf[a:b + 2], klatka["nr"] + 1
                    nowa_klatka.notify_all()
                buf = buf[b + 2:]
        p.kill()
        time.sleep(1)


# ---------------------------------------------------------------- statystyki kolejek routera
def licznik_kolejek():
    prev, t_prev = {}, time.time()
    while not koniec.is_set():
        time.sleep(1)
        if stan["przelaczanie"]:
            prev = {}
            continue
        try:
            dane, t = demo.queue_stats(), time.time()
            dt, t_prev = max(t - t_prev, 0.1), t      # odczyt z routera trwa, więc dzielimy przez rzeczywisty czas
            rows = []
            for name, pkts, drop, backlog in dane:
                p0, d0 = prev.get(name, (pkts, drop))
                prev[name] = (pkts, drop)
                rows.append({"kolejka": name, "pakiety_s": round((pkts - p0) / dt),
                             "odrzucone_s": round((drop - d0) / dt), "w_kolejce": backlog})
            stan["kolejki"] = rows
        except Exception:
            pass


def przelacz(nazwa):
    stan["przelaczanie"], stan["blad"], stan["kolejki"] = True, None, []
    try:
        demo.apply(nazwa)
        stan["wariant"] = nazwa
    except Exception as e:
        stan["blad"] = f"Nie udało się przełączyć na {nazwa}: {e}"
    finally:
        stan["przelaczanie"] = False


# ---------------------------------------------------------------- serwer HTTP (tylko localhost)
class Panel(http.server.BaseHTTPRequestHandler):
    wyniki = {}

    def log_message(self, *a):
        pass

    def wyslij(self, kod, typ, dane):
        self.send_response(kod)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(dane)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(dane)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/":
            self.wyslij(200, "text/html; charset=utf-8", (HERE / "panel.html").read_bytes())
        elif url.path == "/api/stan":
            w = stan["wariant"]
            dane = {**stan, "opis": VARIANTS[w]["opis"] if w else None,
                    "testy": TESTY, "warianty": {k: v["opis"] for k, v in VARIANTS.items()}, "wyniki": self.wyniki}
            self.wyslij(200, "application/json", json.dumps(dane, ensure_ascii=False).encode())
        elif url.path == "/wideo":
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=klatka")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            ostatnia = -1
            try:
                while not koniec.is_set():
                    with nowa_klatka:
                        nowa_klatka.wait_for(lambda: klatka["nr"] != ostatnia or koniec.is_set(), timeout=5)
                        jpg, ostatnia = klatka["jpg"], klatka["nr"]
                    if jpg:
                        self.wfile.write(b"--klatka\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
        else:
            self.wyslij(404, "text/plain", b"brak")

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        if url.path == "/api/wariant":
            nazwa = q.get("nazwa", [""])[0]
            if nazwa not in VARIANTS:
                return self.wyslij(400, "text/plain; charset=utf-8", "nieznany wariant".encode())
            if stan["przelaczanie"]:
                return self.wyslij(409, "text/plain; charset=utf-8", "trwa przełączanie".encode())
            stan["przelaczanie"] = True
            threading.Thread(target=przelacz, args=(nazwa,), daemon=True).start()
            self.wyslij(202, "text/plain", b"ok")
        elif url.path == "/api/koniec":
            self.wyslij(200, "text/plain", b"ok")
            koniec.set()
        else:
            self.wyslij(404, "text/plain", b"brak")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--bez-przegladarki", action="store_true", help="nie otwieraj przeglądarki automatycznie")
    a = ap.parse_args()

    lab.setup()
    lab.stop_processes()
    sh("h2", "pkill -x ffmpeg; true", check=False)
    przelacz("A")
    # H1: materiał w pętli, RTP do H2 przez router (wideo znakowane DSCP EF przez iptables na H1)
    dx("h1", "runuser", "-u", "vlc", "--", "cvlc", "-q", "-I", "dummy", "--loop", "/media/video_tx.ts",
       "--sout", f"#rtp{{dst={lab.H2_IP},port={lab.VIDEO_PORT},mux=ts}}", detach=True)
    threading.Thread(target=czytnik_wideo, daemon=True).start()
    threading.Thread(target=licznik_kolejek, daemon=True).start()

    Panel.wyniki = wczytaj_wyniki()
    try:
        # bez SO_REUSEADDR: na Windows pozwala on "współdzielić" zajęty port z innym programem
        Serwer = type("Serwer", (http.server.ThreadingHTTPServer,), {"allow_reuse_address": False})
        srv = Serwer(("127.0.0.1", a.port), Panel)
    except OSError:
        lab.stop_processes()
        raise SystemExit(f"Port {a.port} jest zajęty przez inny program - uruchom: py panel.py --port {a.port + 1}")
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    adres = f"http://localhost:{a.port}"
    log(f"Panel pokazu: {adres}   (Ctrl+C albo przycisk w panelu kończy pokaz)")
    if not a.bez_przegladarki:
        webbrowser.open(adres)
    try:
        while not koniec.wait(0.5):
            pass
    except KeyboardInterrupt:
        koniec.set()
    finally:
        with nowa_klatka:
            nowa_klatka.notify_all()
        srv.shutdown()
        lab.stop_processes()
        sh("h2", "pkill -x ffmpeg; true", check=False)
        lab.apply_variant("A")
        log("Pokaz zakończony, router bez zakłóceń.")


if __name__ == "__main__":
    main()
