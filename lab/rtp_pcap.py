"""Metryki sieciowe strumienia RTP z plików pcap (slajd 11) - bez zależności zewnętrznych.

Utrata     - numery sekwencyjne RTP: wysłane (wejście routera) vs odebrane (H2)
Jitter     - estymator z RFC 3550 (jak w Wireshark: RTP Stream Analysis), zegar RTP 90 kHz
Przepust.  - bajty IP odebrane / czas trwania strumienia
Opóźnienie - ten sam pakiet (nr sekwencyjny) na wejściu routera i na H2; jeden zegar jądra, więc bez NTP
"""
import statistics
import struct

RTP_CLOCK = 90000


def read_rtp(path, port=5004):
    """Zwraca listę (czas_przybycia_s, seq, rtp_ts, dlugosc_ip, dscp) w kolejności przechwycenia."""
    pk = []
    with open(path, "rb") as f:
        gh = f.read(24)
        if len(gh) < 24:
            return pk
        magic = struct.unpack("<I", gh[:4])[0]
        endian, ns = {0xa1b2c3d4: ("<", False), 0xa1b23c4d: ("<", True),
                      0xd4c3b2a1: (">", False), 0x4d3cb2a1: (">", True)}[magic]
        linktype = struct.unpack(endian + "I", gh[20:24])[0]
        l2 = {1: 14, 113: 16, 276: 20}.get(linktype, 14)   # Ethernet / Linux SLL / SLL2
        while True:
            h = f.read(16)
            if len(h) < 16:
                break
            sec, frac, incl, _ = struct.unpack(endian + "IIII", h)
            d = f.read(incl)
            t = sec + frac / (1e9 if ns else 1e6)
            ip = d[l2:]
            if len(ip) < 20 or ip[0] >> 4 != 4 or ip[9] != 17:
                continue
            ihl = (ip[0] & 15) * 4
            udp = ip[ihl:]
            if len(udp) < 20 or struct.unpack("!H", udp[2:4])[0] != port:
                continue
            rtp = udp[8:]
            seq, ts = struct.unpack("!HI", rtp[2:8])
            pk.append((t, seq, ts, struct.unpack("!H", ip[2:4])[0], ip[1] >> 2))
    return pk


def unwrap(seqs):
    """Rozwija 16-bitowe numery sekwencyjne do rosnących liczb całkowitych."""
    out, base, last = [], 0, None
    for s in seqs:
        if last is not None:
            if s - last < -30000:
                base += 65536
            elif s - last > 30000:
                base -= 65536
        out.append(s + base)
        last = s
    return out


def pct(vals, q):
    v = sorted(vals)
    return v[min(len(v) - 1, int(round(q / 100 * (len(v) - 1))))] if v else None


def metrics(sent_pcap, recv_pcap, playout_buffer_s=1.0):
    sent, recv = read_rtp(sent_pcap), read_rtp(recv_pcap)
    m = {}
    if not sent or not recv:
        return dict(blad="brak pakietów RTP w przechwycie")
    s_seq = unwrap([p[1] for p in sent])
    r_seq = unwrap([p[1] for p in recv])
    # wyrównanie numeracji: pierwszy pakiet po obu stronach może się różnić o pełny cykl 65536 - rzadko, ignorujemy
    s_set, r_set = set(s_seq), set(r_seq)
    m["pakiety_wyslane"] = len(s_set)
    m["pakiety_odebrane"] = len(r_set & s_set)
    m["utrata_proc"] = round(100 * (1 - m["pakiety_odebrane"] / len(s_set)), 3)
    m["duplikaty"] = len(r_seq) - len(set(r_seq))
    mx, reord = -1, 0
    for s in r_seq:
        if s < mx:
            reord += 1
        mx = max(mx, s)
    m["zmiana_kolejnosci"] = reord
    m["dscp_odebrane"] = max(set(p[4] for p in recv), key=[p[4] for p in recv].count)

    # jitter wg RFC 3550, w kolejności przybycia
    j, js, prev = 0.0, [], None
    for (t, _, ts, _, _) in recv:
        if prev is not None:
            d = (t - prev[0]) - ((ts - prev[1]) & 0xFFFFFFFF if ts >= prev[1] else -((prev[1] - ts) & 0xFFFFFFFF)) / RTP_CLOCK
            j += (abs(d) - j) / 16
            js.append(j)
        prev = (t, ts)
    m["jitter_sredni_ms"] = round(1000 * statistics.mean(js), 3) if js else None
    m["jitter_max_ms"] = round(1000 * max(js), 3) if js else None

    dur = recv[-1][0] - recv[0][0]
    m["przepustowosc_mbps"] = round(sum(p[3] for p in recv) * 8 / dur / 1e6, 3) if dur > 0 else None

    # opóźnienie jednokierunkowe przez router (wejście eth0 -> odbiorca H2)
    t_in = {}
    for s, p in zip(s_seq, sent):
        t_in.setdefault(s, p[0])
    delays = [1000 * (p[0] - t_in[s]) for s, p in zip(r_seq, recv) if s in t_in]
    m["opoznienie_srednie_ms"] = round(statistics.mean(delays), 3) if delays else None
    m["opoznienie_p95_ms"] = round(pct(delays, 95), 3) if delays else None
    m["opoznienie_max_ms"] = round(max(delays), 3) if delays else None

    # model bufora odtwarzacza (VLC: network-caching 1000 ms): pakiet spóźniony, jeśli dotarł po
    # chwili, w której powinien zostać odtworzony; przerwa (rebuffering) = seria spóźnionych pakietów
    t0, ts0 = recv[0][0], recv[0][2]
    late, events, in_late = 0, 0, False
    for (t, _, ts, _, _) in sorted(recv, key=lambda p: p[2]):
        due = t0 + ((ts - ts0) & 0xFFFFFFFF) / RTP_CLOCK + playout_buffer_s
        if t > due:
            late += 1
            events += not in_late
            in_late = True
        else:
            in_late = False
    m["spoznione_wzgl_bufora_proc"] = round(100 * late / len(recv), 3)
    m["przerwy_rebuffering"] = events
    # największa przerwa w dostawie pakietów (np. przy przepełnionej kolejce)
    gaps = [b[0] - a[0] for a, b in zip(recv, recv[1:])]
    m["najdluzsza_przerwa_ms"] = round(1000 * max(gaps), 1) if gaps else None
    return m


if __name__ == "__main__":
    import json, sys
    print(json.dumps(metrics(sys.argv[1], sys.argv[2]), indent=2, ensure_ascii=False))
