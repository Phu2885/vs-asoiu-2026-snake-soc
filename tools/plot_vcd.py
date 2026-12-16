#!/usr/bin/env python3
"""Строит временную диаграмму демо-прогона НОД из VCD-файла (замена GTKWave).

Запуск из корня проекта:
    python3 tools/plot_vcd.py                       # sim/out/gcd.vcd -> sim/out/gcd_waveform.png
    python3 tools/plot_vcd.py in.vcd out.png

Нужен matplotlib:  python3 -m pip install --break-system-packages matplotlib
(на Homebrew-Python без этого флага pip откажется ставить пакеты).

Что на диаграмме: такт clk, состояние FSM (F = FETCH, E = EXEC, L = LOAD), pc, ir (hex),
регистры r1 и r2 и ячейка RAM[2] в десятичном виде. Колонки подписаны номером такта:
такт 0 — первый FETCH (сброс снят в середине такта).
"""
import sys

CLK_PERIOD_PS = 10_000          # tb: always #5 clk = ~clk  ->  период 10 нс
CYCLE0_PS = 25_000              # такт 0 начинается с posedge в 25 нс (сброс снимается в 30 нс); FETCH

SIGNALS = [                      # (путь в VCD, подпись, формат)
    ("tb_gcd.clk",                       "clk",     "clk"),
    ("tb_gcd.dut.core.u_cu.state",       "state",   "state"),
    ("tb_gcd.dut.core.pc",               "pc",      "dec"),
    ("tb_gcd.dut.core.ir",               "ir (hex)", "hex"),
    ("tb_gcd.r1",                        "r1",      "dec"),
    ("tb_gcd.r2",                        "r2",      "dec"),
    ("tb_gcd.ram2",                      "RAM[2]",  "ram"),
]
STATE_NAMES = {0: "F", 1: "E", 2: "L"}


def parse_vcd(path):
    """Возвращает ({полный.путь: [(время_пс, значение_строкой), ...]}, момент_конца_записи_пс)."""
    scope, id2names, changes = [], {}, {}
    t, in_defs, skip, t_off = 0, True, False, None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            tok = line.split()
            if not tok:
                continue
            if in_defs:
                if tok[0] == "$scope":
                    scope.append(tok[2])
                elif tok[0] == "$upscope":
                    scope.pop()
                elif tok[0] == "$var":
                    id2names.setdefault(tok[3], []).append(".".join(scope + [tok[4]]))
                elif tok[0] == "$enddefinitions":
                    in_defs = False
                continue
            if tok[0] == "$dumpoff":
                skip, t_off = True, t
                continue
            if tok[0] in ("$dumpon", "$dumpall"):
                skip = False
                continue
            if tok[0] == "$end":
                continue
            c = tok[0][0]
            if c == "#":
                t = int(tok[0][1:])
            elif skip:
                continue
            elif c in "bB":
                changes.setdefault(tok[1], {})[t] = tok[0][1:]
            elif c in "01xXzZ" and tok[0] != "$dumpvars":
                changes.setdefault(tok[0][1:], {})[t] = tok[0][0]
    out = {}
    for ident, names in id2names.items():
        series = sorted(changes.get(ident, {}).items())
        for n in names:
            out[n] = series
    return out, (t_off if t_off is not None else t)


def to_int(s):
    return None if any(ch in s for ch in "xXzZ") else int(s, 2)


def fmt(kind, v):
    if v is None:
        return "x"
    if kind == "hex":
        return f"{v:04X}"
    if kind == "state":
        return STATE_NAMES.get(v, str(v))
    if kind == "ram":
        return "FFFF" if v == 0xFFFF else str(v)
    return str(v)


def segments(series, t_end, kind):
    """Список (t0, t1, значение) для шины: значение держится до следующего изменения."""
    seg = []
    for i, (t0, s) in enumerate(series):
        t1 = series[i + 1][0] if i + 1 < len(series) else t_end
        seg.append((t0, t1, to_int(s)))
    return seg


def main():
    vcd = sys.argv[1] if len(sys.argv) > 1 else "sim/out/gcd.vcd"
    png = sys.argv[2] if len(sys.argv) > 2 else "sim/out/gcd_waveform.png"
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Polygon
    except ImportError:
        sys.exit("Нужен matplotlib:  python3 -m pip install --break-system-packages matplotlib")

    data, t_stop = parse_vcd(vcd)
    missing = [p for p, _, _ in SIGNALS if p not in data or not data[p]]
    if missing:
        sys.exit("В VCD нет сигналов: " + ", ".join(missing) +
                 "\nПересоберите прогон: bash sim/run_gcd.sh (нужна актуальная tb/tb_gcd.v с проводами r1, r2, ram2).")

    n_cycles = -(-(t_stop - CYCLE0_PS) // CLK_PERIOD_PS)    # потолок: сколько тактов записано в VCD
    half = (n_cycles + 1) // 2                              # тактов на верхнюю панель
    panels = [(CYCLE0_PS, CYCLE0_PS + half * CLK_PERIOD_PS),
              (CYCLE0_PS + half * CLK_PERIOD_PS, CYCLE0_PS + n_cycles * CLK_PERIOD_PS)]
    t_end_all = panels[-1][1]

    n_rows = len(SIGNALS)
    fig, axes = plt.subplots(2, 1, figsize=(14, 8.6))
    colors = {"state": "#cfe2ff", "pc": "#e8f0e0", "ir": "#fff2cc", "r1": "#fde2e2", "r2": "#fde2e2", "RAM[2]": "#e2f5ea"}
    for ax, (t0, t1) in zip(axes, panels):
        ax.set_xlim(t0, t1)
        ax.set_ylim(-0.4, n_rows - 0.1)
        ax.invert_yaxis()
        ax.set_yticks(range(n_rows))
        ax.set_yticklabels([lab for _, lab, _ in SIGNALS], fontsize=10, fontweight="bold")
        ax.tick_params(axis="y", length=0)
        # колонки = такты (граница = posedge); сверху номера тактов
        for e in range(t0, t1 + 1, CLK_PERIOD_PS):
            ax.axvline(e, color="#dddddd", lw=0.6, zorder=0)
        cyc_starts = list(range(t0, t1, CLK_PERIOD_PS))
        ax.set_xticks([c + CLK_PERIOD_PS / 2 for c in cyc_starts])
        ax.set_xticklabels([str((c - CYCLE0_PS) // CLK_PERIOD_PS) for c in cyc_starts], fontsize=8)
        ax.xaxis.tick_top()
        ax.tick_params(axis="x", length=0, pad=2)
        for sp in ("right", "bottom"):
            ax.spines[sp].set_visible(False)
        for row, (path, label, kind) in enumerate(SIGNALS):
            series = data[path]
            if kind == "clk":
                pts, last = [], None
                for t, s in series:
                    if last is not None:
                        pts.append((t, last))
                    pts.append((t, int(s)))
                    last = int(s)
                pts.append((t_end_all, last))
                xs = [p[0] for p in pts]
                ys = [row + 0.3 - 0.6 * p[1] for p in pts]
                ax.plot(xs, ys, color="#1f3a68", lw=1.4, drawstyle="default")
                continue
            for s0, s1, v in segments(series, t_end_all, kind):
                a, b = max(s0, t0), min(s1, t1)
                if b <= a:
                    continue
                h, d = 0.34, min(CLK_PERIOD_PS * 0.12, (b - a) / 3)
                poly = Polygon([(a, row), (a + d, row - h), (b - d, row - h), (b, row), (b - d, row + h), (a + d, row + h)],
                               closed=True, fc=colors.get(label.split()[0], "#eeeeee"), ec="#555555", lw=0.8)
                ax.add_patch(poly)
                width_cycles = (b - a) / CLK_PERIOD_PS
                if width_cycles >= 0.9:
                    ax.text((a + b) / 2, row, fmt(kind, v), ha="center", va="center",
                            fontsize=9 if kind != "dec" or v is None or v < 1000 else 8,
                            family="DejaVu Sans Mono")
    axes[0].set_title("Временная диаграмма НОД: gcd(12, 18) = 6.  Колонка = один такт (номер сверху).  "
                      "state: F = FETCH, E = EXEC, L = LOAD", fontsize=11, pad=22)
    fig.text(0.5, 0.005, f"Источник: {vcd}  ·  такт 0 = первый FETCH  ·  на диаграмме тактов: {n_cycles}",
             ha="center", fontsize=8, color="#555555")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(png, dpi=170)
    print("Готово:", png)


if __name__ == "__main__":
    main()
