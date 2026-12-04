"""Wykresy i czułość metryk dla sesji pomiarowej (po analiza.py).

    py wykresy.py wyniki/<sesja>

Tworzy wyniki/<sesja>/wykresy/:
  1_F_vs_G.png            - kluczowe porównanie: jakość, utrata i opóźnienie wideo w funkcji obciążenia
  2_scenariusze_A-E.png   - zbiorczo dla wariantów A-E: VMAF, utrata, jitter, średnie opóźnienie, czas zamrożeń
                            (średnia z powtórzeń, wąsy: 95% przedział ufności)
  3_czulosc_metryk.png    - które metryki najmocniej zależą od konfiguracji (eta^2 z jednoczynnikowej ANOVA)
  czulosc_metryk.csv      - te same liczby w tabeli
"""
import json
import pathlib
import statistics
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, ORANGE = "#257de0", "#f47230"          # sloty 1-2 palety kategorycznej (skill dataviz)
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
SEQ = matplotlib.colors.LinearSegmentedColormap.from_list("seq", ["#f4f9ff", "#9dc8f7", "#257de0", "#0e3d7e"])
T_CRIT = {2: 12.71, 3: 4.30, 4: 3.18, 5: 2.78, 6: 2.57, 7: 2.45, 8: 2.36, 9: 2.31, 10: 2.26}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.grid.axis": "y", "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlecolor": INK, "legend.frameon": False,
})

METRICS = [  # (klucz, etykieta, poziom)
    ("utrata_proc", "utrata pakietów [%]", "sieciowe"),
    ("jitter_sredni_ms", "jitter [ms]", "sieciowe"),
    ("opoznienie_srednie_ms", "opóźnienie [ms]", "sieciowe"),
    ("przepustowosc_mbps", "przepustowość [Mb/s]", "sieciowe"),
    ("psnr_db", "PSNR [dB]", "obiektywne"),
    ("ssim", "SSIM", "obiektywne"),
    ("vmaf", "VMAF", "obiektywne"),
    ("klatki_utracone", "klatki utracone", "aplikacyjne"),
    ("zamrozenia_czas_s", "czas zamrożeń [s]", "aplikacyjne"),
    ("spoznione_wzgl_bufora_proc", "pakiety spóźnione [%]", "aplikacyjne"),
]
GROUPS = {  # zestawy wariantów, w obrębie których liczymy czułość (A = punkt odniesienia)
    "B: utrata": ["A", "B1", "B2"],
    "C: opóźnienie/jitter": ["A", "C1", "C2", "C3", "C4", "C5"],
    "D: pasmo": ["A", "D1", "D2", "D3"],
    "E: pasmo+opóźnienie": ["A", "E1", "E2", "E3", "E4"],
    "F/G: QoS przy przeciążeniu": None,   # wszystkie F*** i G***
}


def load(sess):
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sess.glob("*/run_*/metryki.json")]
    by = {}
    for r in rows:
        by.setdefault(r["wariant"], []).append(r)
    return by


def vals(by, var, key):
    return [r[key] for r in by.get(var, []) if isinstance(r.get(key), (int, float))]


def mean_ci(v):
    if not v:
        return float("nan"), 0.0
    m = statistics.mean(v)
    ci = T_CRIT.get(len(v), 1.96) * statistics.stdev(v) / len(v) ** 0.5 if len(v) > 1 else 0.0
    return m, ci


def eta_squared(groups):
    """Udział wariancji wyjaśnionej przez wariant (0 = metryka nie reaguje, 1 = zależy tylko od konfiguracji)."""
    allv = [x for g in groups for x in g]
    if len(allv) < 3:
        return float("nan")
    gm = statistics.mean(allv)
    ss_tot = sum((x - gm) ** 2 for x in allv)
    ss_b = sum(len(g) * (statistics.mean(g) - gm) ** 2 for g in groups if g)
    return ss_b / ss_tot if ss_tot > 1e-12 else float("nan")


def fig_fg(by, out):
    loads = sorted({int(v[1:]) for v in by if v[0] in "FG"})
    if not loads:
        return
    panels = [("vmaf", "VMAF (wyżej = lepiej)"), ("utrata_proc", "utrata pakietów wideo [%]"),
              ("opoznienie_p95_ms", "opóźnienie wideo, 95. percentyl [ms]")]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    for ax, (key, title) in zip(axes, panels):
        for sc, color, name in (("F", ORANGE, "F: bez QoS (FIFO)"), ("G", BLUE, "G: z QoS (EF)")):
            ms, cis = zip(*[mean_ci(vals(by, f"{sc}{l:03d}", key)) for l in loads])
            ax.errorbar(loads, ms, yerr=cis, color=color, lw=2, marker="o", ms=8, mec="white", mew=2,
                        capsize=3, label=name)
            ax.annotate(sc, (loads[-1], ms[-1]), xytext=(8, 0), textcoords="offset points", color=INK,
                        va="center", fontweight="bold")
        ax.set_title(title, loc="left")
        ax.set_xlabel("obciążenie łącza 10 Mb/s [%]")
        ax.set_xticks(loads)
    axes[0].legend(loc="lower left")
    fig.suptitle("Ta sama sieć, ten sam tłok: F (bez QoS) kontra G (priorytet dla wideo)",
                 x=0.01, ha="left", fontsize=12, fontweight="bold", color=INK)
    fig.text(0.01, -0.02, "Punkty: średnia z powtórzeń; wąsy: 95% przedział ufności.", color=INK2, fontsize=9)
    fig.tight_layout()
    fig.savefig(out / "1_F_vs_G.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def fig_ae(by, out):
    order = [v for v in ["A", "B1", "B2", "C1", "C2", "C3", "C4", "C5", "D1", "D2", "D3", "E1", "E2", "E3", "E4"]
             if v in by]
    if not order:
        return
    panels = [("vmaf", "VMAF [0–100] (wyżej = lepiej)"), ("utrata_proc", "utrata pakietów [%]"),
              ("jitter_sredni_ms", "jitter, RFC 3550 [ms]"), ("opoznienie_srednie_ms", "średnie opóźnienie [ms]"),
              ("zamrozenia_czas_s", "łączny czas zamrożeń obrazu [s]")]
    fig, axes = plt.subplots(len(panels), 1, figsize=(12, 13), sharex=True)
    x = range(len(order))
    for ax, (key, title) in zip(axes, panels):
        ms, cis = zip(*[mean_ci(vals(by, v, key)) for v in order])
        low = [min(c, m) for m, c in zip(ms, cis)]   # metryki nieujemne: wąs nie schodzi poniżej zera
        ax.bar(x, ms, yerr=[low, cis], color=BLUE, width=0.62, capsize=3, error_kw=dict(ecolor=INK2, lw=1))
        ax.set_title(title, loc="left")
        if key == "vmaf":
            ax.set_ylim(0, 100)
        prev = None
        for i, v in enumerate(order):   # separatory między scenariuszami
            if prev and v[0] != prev[0]:
                ax.axvline(i - 0.5, color=GRID, lw=1.5)
            prev = v
    axes[-1].set_xticks(list(x), order)
    descr = {"A": "A: wzorzec", "B": "B: utrata", "C": "C: opóźnienie + jitter", "D": "D: pasmo (TBF)",
             "E": "E: pasmo + opóźnienie"}
    for sc, label in descr.items():
        idx = [i for i, v in enumerate(order) if v[0] == sc]
        if idx:
            axes[-1].annotate(label, ((idx[0] + idx[-1]) / 2, 0), xycoords=("data", "axes fraction"),
                              xytext=(0, -32), textcoords="offset points", ha="center", color=INK2, fontsize=9)
    fig.suptitle("Scenariusze A-E: jak każdy parametr sieci zmienia jakość wideo", x=0.01, ha="left",
                 fontsize=12, fontweight="bold", color=INK)
    fig.text(0.01, -0.01, "Słupki: średnia z powtórzeń danego wariantu; wąsy: 95% przedział ufności (rozkład t).",
             color=INK2, fontsize=9)
    fig.tight_layout()
    fig.savefig(out / "2_scenariusze_A-E.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def sensitivity(by, out):
    table = []
    for gname, members in GROUPS.items():
        members = members or sorted(v for v in by if v[0] in "FG")
        row = {"zestaw": gname}
        for key, label, _ in METRICS:
            row[label] = eta_squared([vals(by, v, key) for v in members if vals(by, v, key)])
        table.append(row)
    labels = [m[1] for m in METRICS]
    with open(out / "czulosc_metryk.csv", "w", encoding="utf-8-sig") as f:
        f.write("zestaw;" + ";".join(labels) + "\n")
        for r in table:
            f.write(r["zestaw"] + ";" + ";".join(f"{r[l]:.3f}".replace(".", ",") for l in labels) + "\n")
    fig, ax = plt.subplots(figsize=(12, 3.8))
    data = [[r[l] for l in labels] for r in table]
    im = ax.imshow(data, cmap=SEQ, vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(len(labels)), labels, rotation=30, ha="right")
    ax.set_yticks(range(len(table)), [r["zestaw"] for r in table])
    ax.grid(False)
    for i, r in enumerate(data):
        for j, v in enumerate(r):
            txt = "–" if v != v else f"{v:.2f}"
            ax.text(j, i, txt, ha="center", va="center", fontsize=9,
                    color="white" if (v == v and v > 0.55) else INK)
    for j0 in (3.5, 6.5):   # granice poziomów: sieciowe | obiektywne | aplikacyjne
        ax.axvline(j0, color="white", lw=3)
    cb = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01)
    cb.set_label("η² (0–1)", color=INK2)
    ax.set_title("Czułość metryk: jak silnie każda metryka zależy od konfiguracji sieci/QoS (η², 0–1)",
                 loc="left")
    fig.tight_layout()
    fig.savefig(out / "3_czulosc_metryk.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def main():
    sess = pathlib.Path(sys.argv[1]).resolve()
    by = load(sess)
    if not by:
        raise SystemExit("Brak metryki.json - najpierw: py analiza.py " + sys.argv[1])
    out = sess / "wykresy"
    out.mkdir(exist_ok=True)
    fig_fg(by, out)
    fig_ae(by, out)
    sensitivity(by, out)
    print(f"Zapisano wykresy w {out}")


if __name__ == "__main__":
    main()
