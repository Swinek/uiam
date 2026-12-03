"""Pokaz na żywo: obraz w osobnym oknie ffplay (jak demo.py), a scenariusze przełącza się przyciskami na stronie.

    py panel.py                 # laboratorium + okno ffplay + strona http://localhost:8765
    py panel.py --port 8766     # inny port

H1 nadaje film w pętli przez VyOS do H2, H2 przekazuje odebrany strumień do Windows (port 5006),
a ffplay pokazuje go w osobnym oknie. Zmiana scenariusza działa w trakcie odtwarzania (kilka sekund).
Ctrl+C albo przycisk "Zakończ pokaz" przywraca router do stanu bez zakłóceń.
"""
import argparse
import http.server
import json
import pathlib
import threading
import urllib.parse
import webbrowser

import demo
import lab
from lab import log
from scenariusze import VARIANTS

HERE = pathlib.Path(__file__).resolve().parent

stan = {"wariant": None, "przelaczanie": False, "blad": None}
koniec = threading.Event()
TYTUL = "Odbiorca H2 (przez VyOS)"
okno = {"wlaczone": False, "proces": None}
okno_lock = threading.Lock()


def otworz_okno():
    """(Ponownie) otwiera okno ffplay. Świeży odtwarzacz po każdej zmianie scenariusza: ffplay nie nadrabia
    opóźnienia nagromadzonego przy przeciążeniu, a uszkodzone dane z poprzedniego scenariusza potrafią go wyłączyć."""
    if not okno["wlaczone"]:
        return
    with okno_lock:
        if okno["proces"] and okno["proces"].poll() is None:
            okno["proces"].kill()
            okno["proces"].wait()
        okno["proces"] = demo.start_viewer(TYTUL)


def przelacz(nazwa):
    stan["przelaczanie"], stan["blad"] = True, None
    try:
        demo.apply(nazwa)
        stan["wariant"] = nazwa
        otworz_okno()
    except Exception as e:
        stan["blad"] = f"Nie udało się przełączyć na {nazwa}: {e}"
    finally:
        stan["przelaczanie"] = False


class Panel(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def wyslij(self, kod, typ, dane):
        self.send_response(kod)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(dane)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(dane)
        except ConnectionError:   # przeglądarka zamknęła połączenie - bez znaczenia
            pass

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/":
            self.wyslij(200, "text/html; charset=utf-8", (HERE / "panel.html").read_bytes())
        elif path == "/api/stan":
            w = stan["wariant"]
            dane = {**stan, "opis": VARIANTS[w]["opis"] if w else None,
                    "warianty": {k: v["opis"] for k, v in VARIANTS.items()}}
            self.wyslij(200, "application/json", json.dumps(dane, ensure_ascii=False).encode())
        else:
            self.wyslij(404, "text/plain", b"brak")

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/api/wariant":
            nazwa = urllib.parse.parse_qs(url.query).get("nazwa", [""])[0]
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
    ap.add_argument("--bez-okna", action="store_true", help="nie otwieraj ffplay (np. własny odtwarzacz na porcie 5006)")
    ap.add_argument("--bez-przegladarki", action="store_true", help="nie otwieraj strony automatycznie")
    a = ap.parse_args()

    # bez SO_REUSEADDR: na Windows pozwala on "współdzielić" zajęty port z innym programem
    Serwer = type("Serwer", (http.server.ThreadingHTTPServer,), {"allow_reuse_address": False, "daemon_threads": True})
    try:
        srv = Serwer(("127.0.0.1", a.port), Panel)
    except OSError:
        raise SystemExit(f"Port {a.port} jest zajęty przez inny program - uruchom: py panel.py --port {a.port + 1}")

    lab.setup()
    lab.stop_processes()
    przelacz("A")
    demo.start_stream()
    okno["wlaczone"] = not a.bez_okna
    otworz_okno()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    adres = f"http://localhost:{a.port}"
    log(f"Sterowanie pokazem: {adres}   (Ctrl+C albo przycisk Zakończ pokaz kończy pokaz)")
    if not a.bez_przegladarki:
        webbrowser.open(adres)
    try:
        while not koniec.wait(0.5):
            p = okno["proces"]
            if p and p.poll() is not None and not stan["przelaczanie"]:   # ffplay zamknięty albo się wysypał
                log("Okno ffplay zamknięte - otwieram ponownie.")
                otworz_okno()
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        okno["wlaczone"] = False
        if okno["proces"]:
            okno["proces"].kill()
        lab.stop_processes()
        lab.apply_variant("A")
        log("Pokaz zakończony, router bez zakłóceń.")


if __name__ == "__main__":
    main()
