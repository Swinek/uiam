"""Analiza sesji pomiarowej: metryki sieciowe, obiektywne, aplikacyjne + zestawienie.

    py analiza.py wyniki/<sesja>            # analizuje przebiegi bez metryki.json (wznowienie po przerwaniu)
    py analiza.py wyniki/<sesja> --od-nowa  # wszystko od nowa

Wynik: <run>/metryki.json, <sesja>/wyniki.csv (przebiegi), <sesja>/podsumowanie.csv (średnia, odch. std, CI95).

Wyrównanie obrazu: nagranie z H2 jest dekodowane, brakujące klatki zastępowane poprzednią (tak jak
zatrzymany obraz w odtwarzaczu), potem porównanie klatka-po-klatce z oryginałem w oknie 3-15 s
(pierwsze 3 s = rozbieg bufora i kolejek).
"""
import argparse
import csv
import glob
import json
import math
import os
import pathlib
import shutil
import statistics
import subprocess

import rtp_pcap

LAB = pathlib.Path(__file__).resolve().parent
REF = LAB / "media" / "video_tx.ts"
FPS, N_FRAMES, WARMUP = 24, 360, 72          # 15 s materiału, z czego 3 s rozbiegu
T_CRIT = {2: 12.71, 3: 4.30, 4: 3.18, 5: 2.78, 6: 2.57, 7: 2.45, 8: 2.36, 9: 2.31, 10: 2.26}


def find_tool(name):
    p = shutil.which(name)
    if p:
        return p
    hits = glob.glob(os.path.expandvars(rf"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\{name}.exe"))
    if hits:
        return hits[0]
    raise SystemExit(f"Nie znaleziono {name} - zainstaluj FFmpeg (winget install Gyan.FFmpeg)")


FFMPEG, FFPROBE = find_tool("ffmpeg"), find_tool("ffprobe")


def _floats(text):
    out = []
    for x in text.split():
        try:
            out.append(float(x))
        except ValueError:
            pass
    return out


def stream_anchor(ts_file):
    """Znacznik czasu (PTS) klatki nr 0 w nagraniu.

    Liczony z nagłówków pakietów TS (pierwsze ~2 s pliku), a nie z pierwszej zdekodowanej klatki:
    jeśli początek strumienia ucierpiał (np. zgubione parametry SPS/PPS), dekoder rusza później,
    a wyrównanie po pierwszej klatce przesunęłoby całe porównanie."""
    out = subprocess.run([FFPROBE, "-v", "quiet", "-select_streams", "v", "-read_intervals", "%+2",
                          "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(ts_file)],
                         capture_output=True, text=True).stdout
    pts = _floats(out)
    return min(pts[:60]) if pts else None


def decoded_indices(ts_file, anchor):
    out = subprocess.run([FFPROBE, "-v", "quiet", "-select_streams", "v", "-show_entries", "frame=pts_time",
                          "-of", "csv=p=0", str(ts_file)], capture_output=True, text=True).stdout
    return {round((p - anchor) * FPS) for p in _floats(out)}


def parse_freezes(path, window):
    """Odcinki zamrożenia [start, koniec] z wyjścia filtra freezedetect."""
    iv, cur = [], None
    for line in (path.read_text().splitlines() if path.exists() else []):
        if "freeze_start=" in line:
            cur = float(line.split("=")[1])
        elif "freeze_end=" in line and cur is not None:
            iv.append((cur, float(line.split("=")[1])))
            cur = None
    if cur is not None:   # zamrożenie trwające do końca okna
        iv.append((cur, window))
    return iv


FREEZE = "freezedetect=n=-60dB:d=0.15"
_ref_freezes = None


def reference_freezes(tmpdir):
    """Odcinki, w których sam oryginał ma (prawie) nieruchomy obraz - nie liczymy ich jako zamrożeń."""
    global _ref_freezes
    if _ref_freezes is None:
        subprocess.run([FFMPEG, "-hide_banner", "-v", "error", "-y", "-i", str(REF), "-vf",
                        f"trim=end_frame={N_FRAMES},setpts=PTS-STARTPTS,trim=start_frame={WARMUP},"
                        f"setpts=PTS-STARTPTS,{FREEZE},metadata=print:file=ref_zamrozenia.txt", "-f", "null", "-"],
                       cwd=tmpdir, capture_output=True)
        f = pathlib.Path(tmpdir) / "ref_zamrozenia.txt"
        _ref_freezes = parse_freezes(f, (N_FRAMES - WARMUP) / FPS)
        f.unlink(missing_ok=True)
    return _ref_freezes


def aligned(k):
    """Nagranie jako ciąg 24 kl./s, w którym pozycja = numer klatki oryginału (k = numer pierwszej zdekodowanej)."""
    lead = f"tpad=start={k}:start_mode=clone" if k >= 0 else f"trim=start_frame={-k},setpts=PTS-STARTPTS"
    return (f"setpts=PTS-STARTPTS,fps={FPS}:round=near,{lead},"
            f"tpad=stop_mode=clone:stop={N_FRAMES}")


def best_shift(run, k0, span=3):
    """Przesunięcie (k0-span ... k0+span) dające największy PSNR na pierwszych 4 s okna analizy."""
    best, best_k = -1.0, k0
    for k in sorted(range(k0 - span, k0 + span + 1), key=lambda x: abs(x - k0)):
        g = (f"[0:v]{aligned(k)},trim=start_frame={WARMUP}:end_frame={WARMUP + 96},setpts=PTS-STARTPTS,"
             f"scale=320:180[d];[1:v]trim=end_frame={WARMUP + 96},setpts=PTS-STARTPTS,trim=start_frame={WARMUP},"
             f"setpts=PTS-STARTPTS,scale=320:180[r];[d][r]psnr")
        r = subprocess.run([FFMPEG, "-hide_banner", "-i", "odebrane.ts", "-i", str(REF), "-filter_complex", g,
                            "-f", "null", "-"], cwd=run, capture_output=True, text=True)
        hit = [l for l in r.stderr.splitlines() if "average:" in l]
        if not hit:
            continue
        v = hit[-1].split("average:")[1].split()[0]
        v = 100.0 if v == "inf" else float(v)
        if v > best + 0.01:   # przy remisie zostaje wyrównanie ze znaczników czasu (pierwsze sprawdzone bliżej k0)
            best, best_k = v, k
    return best_k


def video_metrics(run):
    recv = run / "odebrane.ts"
    if not recv.exists() or recv.stat().st_size < 10000:
        return dict(vmaf=0.0, blad_wideo="brak lub puste nagranie")
    anchor = stream_anchor(recv)
    if anchor is None:
        return dict(vmaf=0.0, blad_wideo="brak pakietów wideo w nagraniu")
    idx = decoded_indices(recv, anchor)
    # brakujące klatki zastępuje poprzednia; jeśli dekoder ruszył dopiero od klatki k > 0,
    # początek uzupełniamy k kopiami pierwszej zdekodowanej klatki (obraz "stoi" do startu)
    k0 = max(0, min(idx)) if idx else 0
    # weryfikacja po treści: gdy zginął nagłówek pierwszej klatki, znacznik czasu wskazuje o 1-2 klatki za daleko
    k = best_shift(run, k0)
    shift = k - k0
    m = dict(klatki_utracone=len([i for i in range(WARMUP, N_FRAMES) if i - shift not in idx]),
             korekta_wyrownania_klatki=shift)
    graph = (
        f"[0:v]{aligned(k)},"
        f"trim=start_frame={WARMUP}:end_frame={N_FRAMES},setpts=PTS-STARTPTS,split[d1][d2];"
        f"[1:v]trim=end_frame={N_FRAMES},setpts=PTS-STARTPTS,trim=start_frame={WARMUP},setpts=PTS-STARTPTS[r];"
        f"[d1][r]libvmaf=feature=name=psnr|name=float_ssim:log_fmt=json:log_path=vmaf.json:n_threads=8[v];"
        f"[d2]{FREEZE},metadata=print:file=zamrozenia.txt,nullsink"
    )
    r = subprocess.run([FFMPEG, "-hide_banner", "-v", "error", "-y", "-i", "odebrane.ts", "-i", str(REF),
                        "-filter_complex", graph, "-map", "[v]", "-f", "null", "-"],
                       cwd=run, capture_output=True, text=True)
    vj = run / "vmaf.json"
    if r.returncode != 0 or not vj.exists():
        return dict(m, vmaf=0.0, blad_wideo=r.stderr[-500:])
    frames = json.loads(vj.read_text())["frames"]
    vm = [f["metrics"]["vmaf"] for f in frames]
    m.update(
        klatki_porownane=len(frames),
        psnr_db=round(statistics.mean(min(f["metrics"]["psnr_y"], 60) for f in frames), 3),
        ssim=round(statistics.mean(f["metrics"]["float_ssim"] for f in frames), 5),
        vmaf=round(statistics.mean(vm), 3),
        vmaf_min=round(min(vm), 3),
        vmaf_p5=round(sorted(vm)[int(0.05 * (len(vm) - 1))], 3),
    )
    # zamrożenia obrazu: >= 0,15 s identycznych klatek, z pominięciem miejsc nieruchomych w samym oryginale
    window = (N_FRAMES - WARMUP) / FPS
    ref_iv = reference_freezes(run)
    def natural(a, b):
        return any(min(b, rb) - max(a, ra) > 0.5 * (b - a) for ra, rb in ref_iv)
    fr = [(a, b) for a, b in parse_freezes(run / "zamrozenia.txt", window) if not natural(a, b)]
    m["zamrozenia_liczba"] = len(fr)
    m["zamrozenia_czas_s"] = round(sum(b - a for a, b in fr), 3)
    # MOS - przybliżenie z VMAF (liniowe odwzorowanie 0-100 -> 1-5); orientacyjne, nie zastępuje ocen ludzi
    m["mos_szacowany"] = round(1 + 4 * m["vmaf"] / 100, 2)
    return m


def background_metrics(run):
    out = {}
    for h in ("h3", "h4"):
        f = run / f"iperf_{h}.json"
        if f.exists():
            try:
                s = json.loads(f.read_text())["end"]["sum"]
                out.setdefault("tlo_utrata_proc", []).append(s.get("lost_percent", 0))
                out.setdefault("tlo_mbps", []).append(s.get("bits_per_second", 0) / 1e6)
            except (KeyError, json.JSONDecodeError):
                pass
    return {"tlo_utrata_proc": round(statistics.mean(out["tlo_utrata_proc"]), 3),
            "tlo_odebrane_mbps": round(sum(out["tlo_mbps"]), 3)} if out else {}


def analyze_run(run):
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    m = dict(meta)
    m.pop("konfiguracja", None)
    m.update(rtp_pcap.metrics(run / "vyos_eth0_in.pcap", run / "h2.pcap"))
    out = rtp_pcap.read_rtp(run / "vyos_eth1_out.pcap")
    m["odrzucone_w_routerze"] = m.get("pakiety_wyslane", 0) - len({p[1] for p in out})
    m.update(background_metrics(run))
    m.update(video_metrics(run))
    (run / "metryki.json").write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    return m


KEY = ["utrata_proc", "jitter_sredni_ms", "przepustowosc_mbps", "opoznienie_srednie_ms", "opoznienie_p95_ms",
       "spoznione_wzgl_bufora_proc", "przerwy_rebuffering", "psnr_db", "ssim", "vmaf", "vmaf_min",
       "klatki_utracone", "zamrozenia_liczba", "zamrozenia_czas_s", "mos_szacowany", "tlo_utrata_proc"]


def summarize(rows):
    by = {}
    for r in rows:
        by.setdefault(r["wariant"], []).append(r)
    out = []
    for var, rs in by.items():
        s = dict(wariant=var, scenariusz=rs[0]["scenariusz"], opis=rs[0]["opis"], n=len(rs))
        for k in KEY:
            vals = [r[k] for r in rs if isinstance(r.get(k), (int, float))]
            if not vals:
                continue
            mean = statistics.mean(vals)
            sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
            s[k] = round(mean, 4)
            s[k + "_sd"] = round(sd, 4)
            s[k + "_ci95"] = round(T_CRIT.get(len(vals), 1.96) * sd / math.sqrt(len(vals)), 4) if len(vals) > 1 else 0
        out.append(s)
    return out


def write_csv(path, rows):
    cols = []
    for r in rows:
        cols += [k for k in r if k not in cols]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:   # BOM - poprawne polskie znaki w Excelu
        w = csv.DictWriter(f, fieldnames=cols, delimiter=";")
        w.writeheader()
        for r in rows:
            w.writerow({k: (str(v).replace(".", ",") if isinstance(v, float) else v) for k, v in r.items()})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sesja")
    ap.add_argument("--od-nowa", action="store_true")
    a = ap.parse_args()
    sess = pathlib.Path(a.sesja).resolve()
    runs = sorted(p.parent for p in sess.glob("*/run_*/meta.json"))
    rows = []
    for i, run in enumerate(runs, 1):
        mf = run / "metryki.json"
        if mf.exists() and not a.od_nowa:
            rows.append(json.loads(mf.read_text(encoding="utf-8")))
            continue
        m = analyze_run(run)
        rows.append(m)
        print(f"[{i}/{len(runs)}] {m['wariant']} powt. {m['powtorzenie']}: utrata {m.get('utrata_proc')}%, "
              f"jitter {m.get('jitter_sredni_ms')} ms, VMAF {m.get('vmaf')}, zamrożenia {m.get('zamrozenia_liczba')}",
              flush=True)
    rows.sort(key=lambda r: (r["wariant"], r["powtorzenie"]))
    write_csv(sess / "wyniki.csv", rows)
    summ = summarize(rows)
    write_csv(sess / "podsumowanie.csv", summ)
    print(f"\n{'wariant':8} {'n':>2} {'utrata%':>8} {'jitter':>7} {'opózn.':>7} {'PSNR':>6} {'SSIM':>7} "
          f"{'VMAF':>6} {'zamroż.':>7}  opis")
    for s in summ:
        print(f"{s['wariant']:8} {s['n']:>2} {s.get('utrata_proc', 0):8.2f} {s.get('jitter_sredni_ms', 0):7.2f} "
              f"{s.get('opoznienie_srednie_ms', 0):7.1f} {s.get('psnr_db', 0):6.1f} {s.get('ssim', 0):7.4f} "
              f"{s.get('vmaf', 0):6.1f} {s.get('zamrozenia_liczba', 0):7.1f}  {s['opis']}")
    print(f"\nZapisano: {sess / 'wyniki.csv'}, {sess / 'podsumowanie.csv'}")


if __name__ == "__main__":
    main()
