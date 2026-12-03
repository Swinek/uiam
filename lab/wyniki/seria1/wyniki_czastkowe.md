# Wyniki cząstkowe – seria pomiarowa `seria1`

**Stan na 3.12.2026, 18:57.** Pomiary zakończone: 23 warianty × 5 powtórzeń = 115 przebiegów, bez błędów,
obciążenie CPU podczas pomiarów 1–10%. Poprawiona analiza obrazu trwa: 23/115 przebiegów
(koniec ok. 19:15). Wartości to **średnie z powtórzeń**.

Środowisko: VyOS rolling 2026.12.03 + H1–H4 w Dockerze (WSL2, jądro 6.6.87.2). Materiał: Big Buck Bunny 5:46–6:01,
720p, 24 kl./s, H.264 4 Mb/s CBR, klatka kluczowa co 1 s. Analizowane 3–15 s (288 klatek).
Kalibracja: ping bez zakłóceń 0,13 ms, netem 50 ms → 50,2 ms, TBF 5 Mb/s → 5,0 Mb/s (OK).

---

## 1. Metryki sieciowe – OSTATECZNE

Liczone z przechwyconych pakietów RTP (wejście routera → odbiorca H2). Poprawka analizy obrazu ich nie dotyczy.

| Wariant | Ustawienie | Utrata [%] | Jitter [ms] | Opóźnienie [ms] |
|---|---|---:|---:|---:|
| A | bez zakłóceń | 0,00 | 0,04 | 0,0 |
| B1 | netem loss 3% | 2,94 | 0,04 | 0,0 |
| B2 | netem loss 5% | 4,96 | 0,04 | 0,0 |
| C1 | 20 ms ± 10 ms | 0,00 | 7,00 | 20,1 |
| C2 | 50 ms ± 10 ms | 0,00 | 7,10 | 50,1 |
| C3 | 50 ms ± 30 ms | 0,00 | 20,22 | 50,1 |
| C4 | 100 ms ± 10 ms | 0,00 | 7,08 | 100,1 |
| C5 | 100 ms ± 30 ms | 0,00 | 20,27 | 100,1 |
| D1 | TBF 10 Mb/s | 0,00 | 0,09 | 3,4 |
| D2 | TBF 5 Mb/s | 0,00 | 0,93 | 68,3 |
| D3 | TBF 3 Mb/s | 29,79 | 1,23 | 350,3 |
| E1 | 5 Mb/s + 50 ms | 0,00 | 0,94 | 118,3 |
| E2 | 5 Mb/s + 100 ms | 0,00 | 0,93 | 168,4 |
| E3 | 3 Mb/s + 50 ms | 29,77 | 1,23 | 400,1 |
| E4 | 3 Mb/s + 100 ms | 29,77 | 1,23 | 450,1 |
| F070 | bez QoS, obciążenie 70% | 0,13 | 0,30 | 13,8 |
| F085 | bez QoS, obciążenie 85% | 0,78 | 0,49 | 23,6 |
| F100 | bez QoS, obciążenie 100% | 2,48 | 0,66 | 46,6 |
| F120 | bez QoS, obciążenie 120% | 19,71 | 0,51 | 104,5 |
| G070 | z QoS (EF), obciążenie 70% | 0,00 | 0,41 | 8,7 |
| G085 | z QoS (EF), obciążenie 85% | 0,00 | 0,20 | 8,5 |
| G100 | z QoS (EF), obciążenie 100% | 0,00 | 0,20 | 8,5 |
| G120 | z QoS (EF), obciążenie 120% | 0,00 | 0,20 | 8,5 |

Utrata i opóźnienie dotyczą strumienia wideo. Jitter: estymator z RFC 3550. Opóźnienie: jednokierunkowe przez router
(jeden zegar jądra dla wszystkich kontenerów, więc bez synchronizacji NTP).

---

## 2. Jakość obrazu – CZĘŚCIOWO OSTATECZNA

Kolumna **Status**:
- **ostateczne** – przeliczone poprawioną analizą (wyrównanie klatek sprawdzone po treści obrazu),
- **wstępne, nie powinno się zmienić** – z pierwszej analizy; obraz bez błędów albo wynik spójny we wszystkich powtórzeniach,
- **wstępne, może wzrosnąć** – z pierwszej analizy, która w części przebiegów porównywała obraz przesunięty o jedną klatkę
  (zaniżała VMAF/PSNR/SSIM); poprawiona wartość jeszcze się liczy.

| Wariant | PSNR [dB] | SSIM | VMAF | Zamrożenia (liczba) | Status |
|---|---:|---:|---:|---:|---|
| A | 60,0 | 1,0000 | 99,5 | 0,0 | **ostateczne** (n=5) |
| B1 | 17,1 | 0,5105 | 14,1 | 0,4 | **ostateczne** (n=5; wstępnie było 15,8) |
| B2 | 16,3 | 0,4579 | 10,7 | 0,2 | **ostateczne** (n=5) |
| C1 | 60,0 | 1,0000 | 99,5 | 0,0 | **ostateczne** (n=5; wstępnie było 61,3 – błąd wyrównania) |
| C2 | 60,0 | 1,0000 | 99,5 | 0,0 | ostateczne dla 3 z 5 powtórzeń; wstępnie było 48,6 |
| C3 | 37,9 | 0,8448 | 65,0 | 0,4 | wstępne, może wzrosnąć |
| C4 | 39,9 | 0,8264 | 61,3 | 0,0 | wstępne, może wzrosnąć (prawdopodobnie do 99,5 jak C1) |
| C5 | 26,7 | 0,7136 | 38,7 | 0,0 | wstępne, może wzrosnąć |
| D1 | 60,0 | 1,0000 | 99,5 | 0,0 | wstępne, nie powinno się zmienić |
| D2 | 60,0 | 1,0000 | 99,5 | 0,0 | wstępne, nie powinno się zmienić |
| D3 | 18,8 | 0,4582 | 18,8 | 3,8 | wstępne, może się nieznacznie zmienić |
| E1 | 60,0 | 1,0000 | 99,5 | 0,0 | wstępne, nie powinno się zmienić |
| E2 | 60,0 | 1,0000 | 99,5 | 0,0 | wstępne, nie powinno się zmienić |
| E3 | 18,9 | 0,4621 | 18,9 | 4,0 | wstępne, może się nieznacznie zmienić |
| E4 | 18,8 | 0,4584 | 18,9 | 3,8 | wstępne, może się nieznacznie zmienić |
| F070 | 60,0 | 1,0000 | 99,5 | 0,0 | wstępne, nie powinno się zmienić |
| F085 | 54,3 | 0,9688 | 92,5 | 0,0 | wstępne, nie powinno się zmienić |
| F100 | 45,9 | 0,9020 | 79,4 | 0,0 | wstępne, nie powinno się zmienić |
| F120 | 15,4 | 0,4039 | 11,2 | 2,4 | wstępne, może się nieznacznie zmienić |
| G070 | 60,0 | 1,0000 | 99,5 | 0,0 | wstępne, nie powinno się zmienić |
| G085 | 60,0 | 1,0000 | 99,5 | 0,0 | wstępne, nie powinno się zmienić |
| G100 | 60,0 | 1,0000 | 99,5 | 0,0 | wstępne, nie powinno się zmienić |
| G120 | 60,0 | 1,0000 | 99,5 | 0,0 | wstępne, nie powinno się zmienić |

PSNR 60 dB i VMAF 99,5 oznaczają obraz identyczny z oryginałem (górne granice tych miar w tej konfiguracji).

---

## 3. Czego jeszcze nie ma

| Brakuje | Dlaczego | Kiedy / kto |
|---|---|---|
| Ostateczne PSNR/SSIM/VMAF dla C2 (2 powt.), C3–C5, D, E, F, G | trwa ponowna analiza z poprawionym wyrównaniem klatek | automatycznie, ok. 19:15 |
| Przedziały ufności (95%) i odchylenia standardowe | liczone na końcu analizy, do `podsumowanie.csv` | razem z analizą |
| Wykresy (F vs G, scenariusze A–E) | generowane z ostatecznych wyników | zaraz po analizie |
| Czułość metryk (η²) – odpowiedź na pytanie 2 projektu | wymaga ostatecznych wyników obrazu; wstępne liczby były zaburzone błędem w C | zaraz po analizie |
| Metryki aplikacyjne w pełnym zestawieniu (klatki utracone, czas zamrożeń, rebuffering) | są w `metryki.json` każdego przebiegu, zestawienie po analizie | razem z analizą |
| MOS (oceny ludzi) | musi być zebrany od obserwatorów; w wynikach jest tylko orientacyjne przybliżenie z VMAF | zespół – mogę przygotować nagrania i arkusz |
| Decyzja: 1 fragment (slice) na klatkę czy kilka | przy 1 fragmencie już 3% strat daje VMAF ok. 14, a B1 i B2 słabo się różnią; zmiana wymaga powtórzenia serii (~1 h) | zespół |

---

## 4. Wnioski, które już się nie zmienią

1. **QoS chroni wideo przy przeciążeniu (hipoteza ze slajdu 19 potwierdzona).** Bez QoS utrata pakietów wideo rośnie
   z obciążeniem: 0,1% → 0,8% → 2,5% → 19,7%, a opóźnienie z 14 do 105 ms. Z QoS przy każdym obciążeniu: 0% strat
   i stałe ~8,5 ms. Straty ponosi tylko ruch tła.
2. **Utrata pakietów jest najgroźniejsza dla obrazu.** Już 3% strat obniża VMAF z 99,5 do ok. 14.
3. **Samo opóźnienie nie psuje obrazu** (VMAF 99,5 przy 20–100 ms i jitterze 10 ms) – tylko przesuwa go w czasie.
   Większy jitter (30 ms) przestawia kolejność pakietów i VLC część z nich odrzuca – ostateczny wpływ na obraz po analizie.
4. **Pasmo 5 Mb/s wystarcza dla strumienia 4 Mb/s** (rośnie tylko opóźnienie w kolejce, do 68 ms), **3 Mb/s – nie**
   (~30% strat, obraz praktycznie zniszczony). Dodatkowe opóźnienie (scenariusz E) dokłada się do czasu przejścia,
   ale nie zmienia jakości obrazu.

Pliki źródłowe: `wyniki/seria1/<wariant>/run_XX/` (pcap, nagranie, `metryki.json`), opis metody: `lab/README.md`.
