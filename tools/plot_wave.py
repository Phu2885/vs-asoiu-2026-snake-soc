#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
plot_wave.py — временные диаграммы из VCD (замена GTKWave, которого нет в Homebrew).

    python3 tools/plot_wave.py sim/out/washing.vcd docs/evidence/washing_wave.png \
        --sig tb_washing.keys:KEYS:bin --sig tb_washing.led:LED:hex --sig tb_washing.tick:TICK:dec \
        --unit ticks --title "Стиральная машина: цикл стирки"

--sig  путь_в_VCD:подпись:формат   (формат: bit | hex | dec | bin | state | line)  — можно несколько раз
       line — числовая линия (счётчики), остальное — «шина» с подписями значений
--t0/--t1 окно по времени в тактах clk (1 такт = 10 нс в тестбенчах проекта); --unit clk|ticks (ось X)
Нужен matplotlib (pip install matplotlib).
"""
import argparse, re, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

CLK_PS = 10_000
STATE = {0: "F", 1: "E", 2: "L"}      # F = FETCH, E = EXEC, L = LOAD


def parse_vcd(path):
    ids, scope, changes, t = {}, [], {}, 0
    parse_vcd.widths = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        defs = True
        for line in f:
            tok = line.split()
            if not tok:
                continue
            if defs:
                if tok[0] == "$scope":
                    scope.append(tok[2])
                elif tok[0] == "$upscope":
                    scope.pop()
                elif tok[0] == "$var":
                    full = ".".join(scope + [tok[4]])
                    ids.setdefault(tok[3], []).append(full)
                    changes[full] = []
                    parse_vcd.widths[full] = int(tok[2])
                elif tok[0] == "$enddefinitions":
                    defs = False
                continue
            c = tok[0][0]
            if c == "#":
                t = int(tok[0][1:])
            elif c in "bB" and len(tok) == 2:
                for n in ids.get(tok[1], []):
                    changes[n].append((t, tok[0][1:]))
            elif c in "01xzXZ" and len(tok[0]) > 1:
                for n in ids.get(tok[0][1:], []):
                    changes[n].append((t, tok[0][0]))
    return changes, t


def val(s):
    return int(s, 2) if re.fullmatch(r"[01]+", s) else None


def label(v, fmt, width):
    if v is None:
        return "x"
    if fmt == "hex":
        return "%0*X" % (max(1, (width + 3) // 4), v)
    if fmt == "bin":
        return format(v, "0%db" % width)
    if fmt == "state":
        return STATE.get(v, str(v))
    return str(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vcd"); ap.add_argument("out")
    ap.add_argument("--sig", action="append", required=True)
    ap.add_argument("--t0", type=float, default=None); ap.add_argument("--t1", type=float, default=None)
    ap.add_argument("--unit", default="clk", choices=["clk", "ticks"])
    ap.add_argument("--title", default="")
    ap.add_argument("--width", type=float, default=13.0)
    a = ap.parse_args()
    ch, t_end = parse_vcd(a.vcd)
    scale = CLK_PS * (256 if a.unit == "ticks" else 1)
    x0 = (a.t0 * CLK_PS / scale) if a.t0 is not None else 0.0
    x1 = (a.t1 * CLK_PS / scale) if a.t1 is not None else t_end / scale
    sigs = []
    for sp in a.sig:
        path, lab, fmt = (sp.split(":") + ["dec"])[:3]
        if path not in ch:
            sys.exit("нет сигнала %s в %s; есть: %s" % (path, a.vcd, ", ".join(sorted(ch))[:400]))
        sigs.append((path, lab, fmt))
    fig, axs = plt.subplots(len(sigs), 1, sharex=True, figsize=(a.width, 0.95 * len(sigs) + 1.2))
    if len(sigs) == 1:
        axs = [axs]
    for ax, (path, lab, fmt) in zip(axs, sigs):
        data = [(t / scale, s) for t, s in ch[path]]
        width = parse_vcd.widths.get(path) or max((len(s) for _, s in data if re.fullmatch(r"[01]+", s)), default=1)
        pts = [(t, val(s)) for t, s in data]
        if fmt == "line":
            xs = [t for t, _ in pts] + [x1]
            ys = [v if v is not None else 0 for _, v in pts]
            ax.step(xs, ys + [ys[-1]], where="post", lw=1.6, color="#1f4e79")
            ax.set_ylim(min(ys) - 0.05 * max(ys), max(ys) * 1.08)
        elif fmt == "bit" or all(len(s) == 1 for _, s in data):
            xs, ys = [], []
            for i, (t, v) in enumerate(pts):
                if xs:
                    xs.append(t); ys.append(ys[-1])
                xs.append(t); ys.append(v if v is not None else 0)
            xs.append(x1); ys.append(ys[-1] if ys else 0)
            ax.step(xs, ys, where="post", lw=1.6, color="#1f4e79")
            ax.set_ylim(-0.3, 1.3); ax.set_yticks([0, 1])
        else:
            segs = list(zip(pts, pts[1:] + [(x1, None)]))
            for (t, v), (tn, _) in segs:
                if tn < x0 or t > x1:
                    continue
                l, r = max(t, x0), min(tn, x1)
                ax.fill_between([l, r], 0, 1, color="#dbe9f6", ec="#1f4e79", lw=1.0)
                need_in = 0.075 * len(label(v, fmt, width)) + 0.06           # дюймов на подпись
                if (r - l) / (x1 - x0) * a.width * 0.9 > need_in:
                    ax.text((l + r) / 2, 0.5, label(v, fmt, width), ha="center", va="center", fontsize=8)
            ax.set_ylim(-0.1, 1.1); ax.set_yticks([])
        ax.set_ylabel(lab, rotation=0, ha="right", va="center", fontsize=10)
        ax.grid(axis="x", alpha=0.25)
        ax.set_xlim(x0, x1)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    axs[-1].set_xlabel("такты clk" if a.unit == "clk" else "тики TICK (1 тик = 256 тактов; 100 тиков = 1 с)")
    if a.title:
        fig.suptitle(a.title, fontsize=12)
    fig.tight_layout()
    fig.savefig(a.out, dpi=140)
    print("записано", a.out)


if __name__ == "__main__":
    main()
