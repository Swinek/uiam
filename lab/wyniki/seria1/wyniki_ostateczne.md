# Wyniki ostateczne – seria pomiarowa `seria1`

**3.12.2026.** 23 warianty × 5 powtórzeń = 115 przebiegów, bez błędów, obciążenie CPU podczas pomiarów 1–10%.
Wartości to **średnie z 5 powtórzeń**; ± to 95% przedział ufności (rozkład t, n=5). Pełne dane:
`podsumowanie.csv` (średnie, odchylenia, przedziały ufności), `wyniki.csv` (każdy przebieg osobno), `wykresy/`.

Środowisko: VyOS rolling 2026.12.03 + H1–H4 w Dockerze (WSL2, jądro 6.6.87.2). Materiał: Big Buck Bunny 5:46–6:01,
720p, 24 kl./s, H.264 4 Mb/s CBR, klatka kluczowa co 1 s, 1 slice na klatkę. Analizowane 3–15 s (288 klatek).
Kalibracja: ping bez zakłóceń 0,13 ms, netem 50 ms → 50,2 ms, TBF 5 Mb/s → 5,0 Mb/s (OK).

---

## 1. Metryki sieciowe (strumień wideo)

| Wariant | Ustawienie | Utrata [%] | Jitter [ms] | Opóźnienie śr. [ms] | Opóźnienie p95 [ms] | Przepustowość [Mb/s] |
|---|---|---:|---:|---:|---:|---:|
| A | bez zakłóceń | 0,00 | 0,04 | 0,0 | 0,0 | 4,26 |
| B1 | netem loss 3% | 2,95 ± 0,16 | 0,04 | 0,0 | 0,1 | 4,14 |
| B2 | netem loss 5% | 4,96 ± 0,23 | 0,04 | 0,0 | 0,1 | 4,05 |
| C1 | 20 ms ± 10 ms | 0,00 | 7,00 | 20,1 | 29,1 | 4,26 |
| C2 | 50 ms ± 10 ms | 0,00 | 7,10 | 50,1 | 59,1 | 4,26 |
| C3 | 50 ms ± 30 ms | 0,00 | 20,22 | 50,1 | 77,1 | 4,25 |
| C4 | 100 ms ± 10 ms | 0,00 | 7,08 | 100,1 | 109,1 | 4,27 |
| C5 | 100 ms ± 30 ms | 0,00 | 20,27 | 100,1 | 127,1 | 4,25 |
| D1 | TBF 10 Mb/s | 0,00 | 0,09 | 3,4 | 24,9 | 4,26 |
| D2 | TBF 5 Mb/s | 0,00 | 0,93 | 68,3 | 225,7 | 4,26 |
| D3 | TBF 3 Mb/s | 29,79 ± 0,03 | 1,23 | 350,3 | 409,0 | 2,97 |
| E1 | 5 Mb/s + 50 ms | 0,00 | 0,94 | 118,3 | 275,8 | 4,26 |
| E2 | 5 Mb/s + 100 ms | 0,00 | 0,93 | 168,4 | 325,8 | 4,26 |
| E3 | 3 Mb/s + 50 ms | 29,77 | 1,23 | 400,1 | 459,0 | 2,97 |
| E4 | 3 Mb/s + 100 ms | 29,77 | 1,23 | 450,1 | 509,0 | 2,97 |
| F070 | bez QoS, tło 70% | 0,13 ± 0,02 | 0,30 | 13,8 | 70,0 | 4,25 |
| F085 | bez QoS, tło 85% | 0,78 ± 0,10 | 0,49 | 23,6 | 89,9 | 4,23 |
| F100 | bez QoS, tło 100% | 2,48 ± 0,13 | 0,66 | 46,6 | 108,2 | 4,15 |
| F120 | bez QoS, tło 120% | 19,71 ± 1,13 | 0,51 | 104,5 | 109,1 | 3,41 |
| G070 | z QoS (EF), tło 70% | 0,00 | 0,41 | 8,7 | 58,8 | 4,02* |
| G085 | z QoS (EF), tło 85% | 0,00 | 0,20 | 8,5 | 58,5 | 4,26 |
| G100 | z QoS (EF), tło 100% | 0,00 | 0,20 | 8,5 | 58,5 | 4,26 |
| G120 | z QoS (EF), tło 120% | 0,00 | 0,20 | 8,5 | 58,5 | 4,26 |

Jitter: estymator z RFC 3550. Opóźnienie: jednokierunkowe przez router (jeden zegar jądra dla wszystkich kontenerów,
więc bez synchronizacji NTP).
\* G070: średnia zaniżona przez powtórzenie 3, w którym VLC na H1 wstrzymał nadawanie na 6,5 s (przerwa po stronie
nadawcy, nie sieci: 0% strat, wszystkie 6526 pakietów dotarły, obraz bez błędów). Pozostałe powtórzenia: 4,26 Mb/s.

**Ruch tła (F/G), utrata [%]:** F – 0,06 / 0,39 / 1,10 / 10,43; G – 0 / 0 / 1,26 / 17,96 (dla 70 / 85 / 100 / 120%).
Z QoS przy przeciążeniu straty przejmuje w całości ruch tła.

---

## 2. Jakość obrazu i metryki aplikacyjne

| Wariant | PSNR [dB] | SSIM | VMAF | Klatki utracone | Czas zamrożeń [s] |
|---|---:|---:|---:|---:|---:|
| A | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| B1 | 17,1 | 0,5105 | 14,1 ± 4,3 | 9,2 | 0,08 |
| B2 | 16,3 | 0,4579 | 10,7 ± 3,0 | 14,2 | 0,04 |
| C1 | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| C2 | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| C3 | 43,7 | 0,9281 | 81,3 ± 12,9 | 0,4 | 0,07 |
| C4 | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| C5 | 44,1 | 0,9191 | 81,3 ± 10,8 | 0,2 | 0 |
| D1 | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| D2 | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| D3 | 18,6 | 0,4559 | 18,6 ± 0,6 | 56,8 | 1,37 |
| E1 | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| E2 | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| E3 | 18,6 | 0,4508 | 18,9 ± 0,2 | 57,2 | 1,59 |
| E4 | 18,9 | 0,4600 | 18,8 ± 0,2 | 58,4 | 1,56 |
| F070 | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| F085 | 54,3 | 0,9688 | 92,5 ± 1,3 | 1,6 | 0 |
| F100 | 45,9 | 0,9020 | 79,4 ± 4,3 | 3,0 | 0 |
| F120 | 15,2 | 0,3974 | 11,3 ± 0,8 | 34,0 | 0,38 |
| G070 | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| G085 | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| G100 | 60,0 | 1,0000 | 99,5 | 0 | 0 |
| G120 | 60,0 | 1,0000 | 99,5 | 0 | 0 |

PSNR 60 dB i VMAF 99,5 oznaczają obraz identyczny z oryginałem (górne granice tych miar w tej konfiguracji).
Klatki utracone: z 288 klatek okna analizy. Zamrożenia: ≥ 0,15 s identycznych klatek, bez miejsc nieruchomych w oryginale.

---

## 3. Czułość metryk (η², `wykresy/czulosc_metryk.csv`)

η² = jaka część zmienności metryki wynika ze zmiany ustawienia w danym zestawie (0 = metryka nie reaguje, 1 = reaguje w pełni).

| Zestaw | Utrata | Jitter | Opóźnienie | PSNR | SSIM | VMAF | Klatki utracone | Czas zamrożeń |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| B: utrata | 1,00 | 0,01 | 0,02 | 1,00 | 0,99 | 1,00 | 0,81 | 0,15 |
| C: opóźnienie/jitter | – | 1,00 | 1,00 | 0,89 | 0,69 | 0,75 | 0,26 | 0,36 |
| D: pasmo | 1,00 | 1,00 | 1,00 | 1,00 | 1,00 | 1,00 | 0,98 | 0,89 |
| E: pasmo+opóźnienie | 1,00 | 1,00 | 1,00 | 1,00 | 1,00 | 1,00 | 1,00 | 1,00 |
| F/G: QoS przy przeciążeniu | 1,00 | 0,53 | 1,00 | 1,00 | 1,00 | 1,00 | 0,99 | 0,58 |

---

## 4. Wnioski

1. **QoS chroni wideo przy przeciążeniu (hipoteza ze slajdu 19 potwierdzona).** Bez QoS utrata pakietów wideo rośnie
   z obciążeniem: 0,1% → 0,8% → 2,5% → 19,7%, a VMAF spada 99,5 → 92,5 → 79,4 → 11,3. Z QoS przy każdym obciążeniu
   (do 120%) wideo ma 0% strat, stałe ~8,5 ms opóźnienia i obraz identyczny z oryginałem. Straty ponosi tylko ruch tła.
2. **Utrata pakietów jest najgroźniejsza dla obrazu.** Już 3% strat obniża VMAF z 99,5 do ok. 14, a 5% do ok. 11.
   Duży spadek wynika z kodowania z jednym fragmentem (slice) na klatkę: utracony pakiet psuje resztę klatki
   i błąd przenosi się do następnej klatki kluczowej.
3. **Samo opóźnienie nie psuje obrazu**: VMAF 99,5 przy 20–100 ms i jitterze ±10 ms. Opóźnienie tylko przesuwa obraz
   w czasie (ważne przy rozmowach na żywo, nie przy odtwarzaniu).
4. **Duży jitter (±30 ms) obniża jakość do VMAF ok. 81**, mimo zerowej utraty w sieci: netem przestawia kolejność pakietów,
   a VLC odrzuca część pakietów przestawionych. Wynik jest bardzo zmienny między powtórzeniami (± 11–13).
5. **Pasmo 5 Mb/s wystarcza dla strumienia 4 Mb/s** (rośnie tylko opóźnienie w kolejce, do 68 ms średnio),
   **3 Mb/s – nie** (~30% strat, VMAF ok. 19, ponad 1,3 s zamrożeń). Dodatkowe opóźnienie (scenariusz E) dokłada się
   do czasu przejścia, ale nie zmienia jakości obrazu.
6. **Pytanie 2 projektu – które metryki najlepiej opisują jakość:** PSNR, SSIM i VMAF reagują we wszystkich zestawach
   (η² 0,69–1,00); PSNR był najczulszy na jitter (0,89). Z metryk sieciowych tylko **utrata pakietów** idzie w parze
   z jakością obrazu; jitter i opóźnienie same w sobie jej nie przewidują (np. C2 i C3 mają to samo opóźnienie,
   a różną jakość; D2 ma 68 ms opóźnienia i obraz bez błędów). Zamrożenia pojawiają się dopiero przy dużych stratach.

---

## 5. Do decyzji zespołu / poza zakresem pomiarów

| Temat | Opis |
|---|---|
| MOS (oceny ludzi) | w wynikach jest tylko przybliżenie z VMAF (1 + 4·VMAF/100); właściwy MOS wymaga obserwatorów – mogę przygotować nagrania i arkusz ocen |
| 1 fragment (slice) na klatkę czy kilka | przy kilku fragmentach straty 3% i 5% psułyby mniej i lepiej się różniły; zmiana wymaga powtórzenia serii (~1 h pomiarów + ~15 min analizy) |

Pliki źródłowe: `wyniki/seria1/<wariant>/run_XX/` (`metryki.json` w repozytorium; pcap i nagrania tylko lokalnie,
odtwarzalne skryptem `pomiary.py`), opis metody: `lab/README.md`.
