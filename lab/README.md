# Laboratorium: wpływ QoS na jakość transmisji wideo

Środowisko z prezentacji (slajd 15) w kontenerach Docker: **H1** (nadawca VLC) → **VyOS** (QoS) → **H2** (odbiorca VLC),
plus **H3/H4** (ruch tła iperf3). Wąskim gardłem jest interfejs `eth1` routera (w stronę H2).

| Kontener | Adres | Rola |
|---|---|---|
| h1 | 10.10.1.10 | VLC wysyła `media/video_tx.ts` przez RTP (MPEG-TS), wideo znakowane DSCP EF (46) |
| vyos | 10.10.1.1 / 10.10.2.1 / 10.10.3.1 | router VyOS (rolling 2026.12.03), kolejki, netem, TBF, tcpdump na eth0 i eth1 |
| h2 | 10.10.2.10 | VLC odbiera RTP i zapisuje strumień, tcpdump |
| h3, h4 | 10.10.3.10, .11 | ruch tła UDP (iperf3) w scenariuszach F/G |

## Wymagania

Windows + Docker Desktop (WSL2), Python 3 z `matplotlib`, FFmpeg z libvmaf (`winget install Gyan.FFmpeg`).
Obrazy: `qos-host:1` (budowany z `host/Dockerfile`) i `vyos:rolling-20261203` (import z ISO VyOS, patrz niżej).

## Użycie

```powershell
docker compose up -d                                   # start (VyOS potrzebuje ~20 s)
py pomiary.py --kalibracja                             # sprawdzenie środowiska: ping, netem 50 ms, TBF 5 Mb/s
py pomiary.py all --powtorzenia 5 --sesja seria1       # pełna seria (~55 min); albo np. "C" / "F G" / "B1 D3"
py analiza.py wyniki/seria1                            # metryki -> wyniki.csv, podsumowanie.csv (~15 min)
py wykresy.py wyniki/seria1                            # wykresy + czułość metryk
py demo.py F100 G100                                   # pokaz na żywo (Enter = zmiana scenariusza)
docker compose down                                    # koniec
```

Pomiarów nie da się prowadzić równolegle z pokazem (to te same kontenery).

## Scenariusze (`scenariusze.py`)

| Wariant | Ustawienie na eth1 VyOS |
|---|---|
| A | brak zakłóceń |
| B1, B2 | `netem loss 3%`, `5%` |
| C1–C5 | `netem delay 20/50/50/100/100ms 10/10/30/10/30ms` |
| D1–D3 | `tbf rate 10/5/3mbit burst 32kbit latency 400ms` |
| E1–E4 | netem 50/100 ms + TBF 5/3 Mb/s (TBF jako kolejka potomna netem) |
| F070–F120 | VyOS `shaper` 10 Mb/s, jedna kolejka FIFO (100 pakietów) + tło 70/85/100/120% łącza |
| G070–G120 | to samo łącze i długość kolejek, wideo (EF) w klasie priorytetowej z gwarancją 80% (LLQ na HTB) |

Konfiguracje VyOS: `vyos/conf/*.conf` (wczytywane przez `vyos/vyos-cfg.sh` w jednej sesji `configure` + `commit`).

## Co zapisuje każdy przebieg (`wyniki/<sesja>/<wariant>/run_XX/`)

`vyos_eth0_in.pcap` (wejście routera), `vyos_eth1_out.pcap` (wyjście), `h2.pcap` (odbiorca) - można je otworzyć
w Wiresharku (Telephony → RTP → RTP Streams; port 5004 zdekodować jako RTP), `odebrane.ts` (nagranie odebrane przez VLC),
`tc_przed.txt` / `tc_po.txt` (stan kolejek i liczniki odrzuceń), `vyos_qos.txt`, `iperf_h3/h4.json`, `meta.json`
(czas, obciążenie CPU), a po analizie `metryki.json`, `vmaf.json`.

## Decyzje metodyczne (warto opisać w sprawozdaniu)

1. **Materiał**: Big Buck Bunny (© Blender Foundation, CC BY 3.0), fragment 5:46–6:01, 1280×720, 24 kl./s, H.264 High,
   4 Mb/s CBR, klatka kluczowa co 1 s. Wybrany automatycznie: najwięcej ruchu (TI wg ITU-T P.910) bez cięć montażowych.
   Analizujemy 3–15 s (288 klatek); pierwsze 3 s to rozbieg bufora i kolejek.
2. **`video_tx.ts` ma 19 s** (15 s materiału + 4 s zapasu), bo VLC przy `--play-and-exit` ucina ostatnie ~2,5 s.
   Do porównania bierzemy tylko pierwsze 15 s.
3. **Jitter przez `tc netem`**, nie przez CLI VyOS - `network-emulator` w VyOS nie ma parametru jitter.
   Jitter netem zmienia kolejność pakietów; VLC odrzuca część pakietów spóźnionych/przestawionych - to realny efekt dla odtwarzacza.
4. **Odbiorca zapisuje surowy strumień** (`--demux=dump`), a nie przepakowany (`--sout`): przepakowanie wyrzucało każdą
   klatkę z ubytkiem, a odtwarzacz pokazuje ją z artefaktami.
5. **Wyrównanie klatek** po znacznikach czasu z pakietów TS, zweryfikowane po treści (spośród przesunięć ±3 klatki
   wybierane to z najwyższym PSNR na pierwszych 4 s okna; korekta zapisana w `korekta_wyrownania_klatki`).
   Potrzebne, bo przy jitterze/utracie ginie czasem nagłówek pierwszej klatki i znacznik czasu wskazuje o klatkę za daleko -
   bez tej korekty VMAF spadał do stałej wartości ~36 przy obrazie w rzeczywistości bez błędów.
   Brakujące klatki zastępowane poprzednią (jak zatrzymany obraz).
6. **G = LLQ na HTB z gwarancją 80% dla wideo.** W HTB priorytet dotyczy tylko pożyczania nadwyżki pasma, więc gwarancja
   klasy wideo musi pokrywać jej szczyty (pierwsza wersja z 50% gubiła 1,5% pakietów wideo przy 100% obciążenia).
7. **Obciążenie 120%** dodane do F/G, żeby pokazać pełne przeciążenie (hipoteza ze slajdu 19).
8. **Opóźnienie** mierzone między wejściem routera a H2 - wszystkie kontenery mają jeden zegar jądra, więc bez NTP.
9. **Zamrożenia**: freezedetect (≥ 0,15 s identycznych klatek), z pominięciem miejsc nieruchomych w samym oryginale.
   **Rebuffering**: model bufora odtwarzacza 1 s (domyślny `network-caching` VLC) liczony z czasów przybycia pakietów.
10. **MOS** w wynikach to tylko przybliżenie z VMAF (1 + 4·VMAF/100); właściwy MOS - oceny obserwatorów.
11. **Jedna „slice” na klatkę** (domyślne x264): utrata jednego pakietu psuje resztę klatki, stąd duży spadek VMAF już przy 3% strat.
12. **Przebiegi przeplatane** (powtórzenie 1 wszystkich wariantów, potem 2…), żeby ewentualny dryf środowiska nie obciążał
    jednego scenariusza. Przebiegi z obciążeniem CPU > 80% są oznaczane w logu.

## Odtworzenie obrazu VyOS

```bash
curl -LO https://github.com/vyos/vyos-nightly-build/releases/download/2026.12.03-0022-rolling/vyos-2026.12.03-0022-rolling-generic-amd64.iso
docker run --rm -v "$PWD":/dl debian:bookworm-slim sh -c "apt-get update && apt-get install -y squashfs-tools libarchive-tools && \
  cd /tmp && bsdtar -xf /dl/vyos-*.iso live/filesystem.squashfs && unsquashfs -d /rootfs live/filesystem.squashfs && tar -C /rootfs -cf /dl/vyos-rootfs.tar ."
docker import vyos-rootfs.tar vyos:rolling-20261203
docker build -t qos-host:1 host/
```

Dla innych osób z zespołu najprościej: `docker save vyos:rolling-20261203 qos-host:1 -o obrazy.tar` i `docker load -i obrazy.tar`.
