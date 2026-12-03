"""Seria pomiarów: każdy wariant x N powtórzeń, przebiegi przeplatane (powt. 1 wszystkich wariantów, potem 2...).

Przykłady:
    py pomiary.py --kalibracja                      # tylko kalibracja środowiska
    py pomiary.py A B C D E F G --powtorzenia 5     # pełna seria
    py pomiary.py C --powtorzenia 5 --sesja osoba2  # tylko scenariusz C (podział na osoby)

Wyniki: wyniki/<sesja>/<wariant>/run_XX/  (pcap z 3 punktów, nagranie z VLC na H2, konfiguracja, metadane).
Analiza: py analiza.py wyniki/<sesja>
"""
import argparse
import datetime
import platform
import re
import subprocess
import time

import lab
from lab import log, dx, sh
from scenariusze import VARIANTS, expand

VIDEO = "/media/video_tx.ts"   # 15 s materiału + 4 s zapasu (VLC ucina końcówkę przy wyjściu)
SNAPLEN = 200                  # nagłówki IP/UDP/RTP + początek ładunku - wystarcza do metryk sieciowych


def run_once(variant, rep, host_dir, cont_dir):
    v = VARIANTS[variant]
    host_dir.mkdir(parents=True, exist_ok=True)
    lab.stop_processes()
    applied = lab.apply_variant(variant)
    (host_dir / "tc_przed.txt").write_text(sh("vyos", "tc -s qdisc show dev eth1; tc class show dev eth1"))
    qos_lines = [l for l in lab.vyos_show("show configuration commands").splitlines() if l.startswith("set qos")]
    (host_dir / "vyos_qos.txt").write_text("\n".join(qos_lines) or "(brak konfiguracji QoS w VyOS)")
    # przechwyty: wejście routera (od H1), wyjście routera (do H2), odbiorca H2
    cap = f"tcpdump -Z root -U -s {SNAPLEN} -w {{f}} -i {{i}} udp port {lab.VIDEO_PORT}"
    dx("vyos", "sh", "-c", cap.format(f=f"{cont_dir}/vyos_eth0_in.pcap", i="eth0"), detach=True)
    dx("vyos", "sh", "-c", cap.format(f=f"{cont_dir}/vyos_eth1_out.pcap", i="eth1"), detach=True)
    dx("h2", "sh", "-c", cap.format(f=f"{cont_dir}/h2.pcap", i="eth0"), detach=True)
    # odbiorca: VLC odbiera RTP (bufor, kolejność pakietów) i zapisuje surowy strumień TS - uszkodzone
    # klatki zostają w pliku (przepakowanie przez --sout odrzucałoby każdą klatkę z ubytkiem)
    dx("h2", "runuser", "-u", "vlc", "--", "cvlc", "-q", "-I", "dummy", f"rtp://@:{lab.VIDEO_PORT}",
       "--demux=dump", f"--demuxdump-file={cont_dir}/odebrane.ts", "--run-time", "40", "vlc://quit",
       detach=True)
    bg = None
    if v.get("load"):
        bg = lab.start_background(v["load"], duration=24, outdir=cont_dir)
        time.sleep(2)  # kolejka zdąży się zapełnić, zanim ruszy wideo
    time.sleep(1)
    cpu0, t0 = lab.cpu_snapshot(), time.time()
    dx("h1", "runuser", "-u", "vlc", "--", "cvlc", "-q", "-I", "dummy", VIDEO,
       "--sout", f"#rtp{{dst={lab.H2_IP},port={lab.VIDEO_PORT},mux=ts}}", "--play-and-exit", timeout=90)
    t1, cpu1 = time.time(), lab.cpu_snapshot()
    time.sleep(2.5)  # ostatnie pakiety (opóźnienie do 100 ms + kolejki) dochodzą do H2
    sh("h2", "pkill -INT -x vlc; true", check=False)
    sh("vyos", "pkill -INT -x tcpdump; true", check=False)
    sh("h2", "pkill -INT -x tcpdump; true", check=False)
    time.sleep(1)
    (host_dir / "tc_po.txt").write_text(sh("vyos", "tc -s qdisc show dev eth1; tc -s class show dev eth1"))
    lab.stop_processes()
    busy = lab.cpu_busy_pct(cpu0, cpu1)
    meta = dict(wariant=variant, scenariusz=variant[0], opis=v["opis"], powtorzenie=rep,
                start=datetime.datetime.fromtimestamp(t0).isoformat(timespec="seconds"),
                czas_nadawania_s=round(t1 - t0, 2), cpu_zajetosc_proc=busy,
                obciazenie_lacza=v.get("load"), tlo_mbps=round(bg, 3) if bg else None, konfiguracja=applied)
    lab.write_json(host_dir / "meta.json", meta)
    return meta


def calibrate(outdir_host):
    """Sprawdza, czy środowisko robi to, co deklarujemy: netem 50 ms, TBF 5 Mb/s, brak strat bez zakłóceń."""
    log("Kalibracja...")
    res = {}
    lab.apply_variant("A")
    out = sh("h1", f"ping -c 20 -i 0.2 -q {lab.H2_IP}")
    res["ping_bez_zaklocen_ms"] = float(re.search(r"= [\d.]+/([\d.]+)/", out).group(1))
    dx("vyos", "tc", "qdisc", "replace", "dev", "eth1", "root", "netem", "delay", "50ms")
    out = sh("h1", f"ping -c 20 -i 0.2 -q {lab.H2_IP}")
    res["ping_netem_50ms_ms"] = float(re.search(r"= [\d.]+/([\d.]+)/", out).group(1))
    dx("vyos", "tc", "qdisc", "replace", "dev", "eth1", "root", "tbf", "rate", "5mbit", "burst", "32kbit",
       "latency", "400ms")
    sh("h2", "iperf3 -s -1 -D -p 5201")
    time.sleep(0.5)
    out = sh("h1", f"iperf3 -c {lab.H2_IP} -p 5201 -u -b 10M -l 1316 -t 4")
    m = re.search(r"([\d.]+) Mbits/sec\s+[\d.]+ ms\s+\d+/\d+ \([\d.]+%\)\s+receiver", out)
    res["tbf_5mbit_odebrane_mbps"] = float(m.group(1)) * 1.032 if m else None  # + nagłówki UDP/IP
    lab.apply_variant("A")
    ok = (res["ping_bez_zaklocen_ms"] < 5 and 45 <= res["ping_netem_50ms_ms"] <= 56
          and res["tbf_5mbit_odebrane_mbps"] and 4.6 <= res["tbf_5mbit_odebrane_mbps"] <= 5.3)
    res["wynik"] = "OK" if ok else "NIEZGODNOŚĆ - sprawdź środowisko przed pomiarami"
    lab.write_json(outdir_host / "kalibracja.json", res)
    log(f"Kalibracja: {res}")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("warianty", nargs="*", default=[], help="np. A B C1 F G albo all")
    ap.add_argument("--powtorzenia", type=int, default=5)
    ap.add_argument("--sesja", default=datetime.datetime.now().strftime("%Y%m%d-%H%M"))
    ap.add_argument("--kalibracja", action="store_true", help="tylko kalibracja")
    ap.add_argument("--bez-kalibracji", action="store_true")
    a = ap.parse_args()

    sess_host = lab.LAB / "wyniki" / a.sesja
    sess_host.mkdir(parents=True, exist_ok=True)
    lab.setup()
    if a.kalibracja or not a.bez_kalibracji:
        if not calibrate(sess_host) and not a.kalibracja:
            raise SystemExit("Kalibracja nie przeszła - przerywam (wyniki byłyby niewiarygodne).")
    if a.kalibracja:
        return
    variants = expand(a.warianty or ["all"])
    lab.write_json(sess_host / "srodowisko.json", dict(
        komputer=platform.node(), procesor=platform.processor(), system=platform.platform(),
        jadro=sh("vyos", "uname -r").strip(),
        docker=subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                              capture_output=True, text=True).stdout.strip(),
        vyos=dx("vyos", "sh", "-c", ". /etc/os-release; echo $VERSION_ID").strip(),
        warianty=variants, powtorzenia=a.powtorzenia))
    total, done, t_start = len(variants) * a.powtorzenia, 0, time.time()
    log(f"Sesja {a.sesja}: {len(variants)} wariantów x {a.powtorzenia} powtórzeń = {total} przebiegów")
    for rep in range(1, a.powtorzenia + 1):
        for var in variants:
            rd = f"{var}/run_{rep:02d}"
            meta = run_once(var, rep, sess_host / rd, f"/wyniki/{a.sesja}/{rd}")
            done += 1
            eta = (time.time() - t_start) / done * (total - done)
            warn = "  [UWAGA: wysokie obciążenie CPU]" if (meta["cpu_zajetosc_proc"] or 0) > 80 else ""
            log(f"[{done}/{total}] {var} powt. {rep}: {meta['opis']} | CPU {meta['cpu_zajetosc_proc']}%"
                f" | zostało ~{eta / 60:.0f} min{warn}")
    lab.apply_variant("A")
    log(f"Koniec. Analiza: py analiza.py wyniki/{a.sesja}")


if __name__ == "__main__":
    main()
