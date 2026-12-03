"""Definicje wariantów scenariuszy A-G (slajdy 17-19 prezentacji).

Wąskim gardłem jest zawsze interfejs eth1 routera VyOS (w stronę H2).
- A-E: emulacja warunków sieci poleceniami `tc` (netem, TBF) - dokładnie jak na slajdzie 9.
  (network-emulator w VyOS nie ma parametru jitter, dlatego netem ustawiamy bezpośrednio.)
- F, G: kolejki skonfigurowane w VyOS (vyos/conf/F.conf, G.conf) + ruch tła z H3 i H4.
"""

TBF = "tbf rate {r}mbit burst 32kbit latency 400ms"

LINK_MBPS = 10.0        # przepustowość łącza w scenariuszach F/G
VIDEO_WIRE_MBPS = 4.25  # wideo na łączu (4 Mb/s + nagłówki TS/RTP/UDP/IP) - zmierzone w scenariuszu A


def _netem(delay, jitter):
    return [f"qdisc replace dev eth1 root netem delay {delay}ms {jitter}ms"]


def _tbf_netem(rate, delay):
    return [f"qdisc replace dev eth1 root handle 1: netem delay {delay}ms",
            f"qdisc add dev eth1 parent 1:1 handle 10: " + TBF.format(r=rate)]


VARIANTS = {
    "A":  dict(opis="transmisja referencyjna, bez zakłóceń", tc=[]),
    "B1": dict(opis="utrata pakietów 3%", tc=["qdisc replace dev eth1 root netem loss 3%"]),
    "B2": dict(opis="utrata pakietów 5%", tc=["qdisc replace dev eth1 root netem loss 5%"]),
    "C1": dict(opis="opóźnienie 20 ms, jitter 10 ms", tc=_netem(20, 10)),
    "C2": dict(opis="opóźnienie 50 ms, jitter 10 ms", tc=_netem(50, 10)),
    "C3": dict(opis="opóźnienie 50 ms, jitter 30 ms", tc=_netem(50, 30)),
    "C4": dict(opis="opóźnienie 100 ms, jitter 10 ms", tc=_netem(100, 10)),
    "C5": dict(opis="opóźnienie 100 ms, jitter 30 ms", tc=_netem(100, 30)),
    "D1": dict(opis="przepustowość 10 Mb/s (TBF)", tc=["qdisc replace dev eth1 root " + TBF.format(r=10)]),
    "D2": dict(opis="przepustowość 5 Mb/s (TBF)", tc=["qdisc replace dev eth1 root " + TBF.format(r=5)]),
    "D3": dict(opis="przepustowość 3 Mb/s (TBF)", tc=["qdisc replace dev eth1 root " + TBF.format(r=3)]),
    "E1": dict(opis="5 Mb/s + 50 ms", tc=_tbf_netem(5, 50)),
    "E2": dict(opis="5 Mb/s + 100 ms", tc=_tbf_netem(5, 100)),
    "E3": dict(opis="3 Mb/s + 50 ms", tc=_tbf_netem(3, 50)),
    "E4": dict(opis="3 Mb/s + 100 ms", tc=_tbf_netem(3, 100)),
}

# F/G: obciążenie łącza 10 Mb/s (wideo + tło). 120% dodane, żeby pokazać pełne przeciążenie.
for load in (70, 85, 100, 120):
    VARIANTS[f"F{load:03d}"] = dict(opis=f"bez QoS (FIFO), obciążenie {load}%", vyos="F.conf", load=load / 100)
    VARIANTS[f"G{load:03d}"] = dict(opis=f"z QoS (priorytet EF), obciążenie {load}%", vyos="G.conf", load=load / 100)


def background_mbps(load):
    """Łączna przepływność ruchu tła (H3+H4) potrzebna do uzyskania zadanego obciążenia łącza.
    iperf3 -b liczy ładunek UDP; na łączu dochodzi ~3% nagłówków (42 B na 1316 B)."""
    return max(0.0, (load * LINK_MBPS - VIDEO_WIRE_MBPS) / 1.032)


def expand(names):
    """'C' -> C1..C5, 'F' -> F070..F120, 'B2' -> B2, 'all' -> wszystko."""
    out = []
    for n in names:
        if n.lower() in ("all", "wszystko"):
            return list(VARIANTS)
        hits = [v for v in VARIANTS if v == n or (len(n) == 1 and v.startswith(n))]
        if not hits:
            raise SystemExit(f"Nieznany scenariusz/wariant: {n}. Dostępne: {', '.join(VARIANTS)}")
        out += [h for h in hits if h not in out]
    return out
