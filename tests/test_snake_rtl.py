#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Прошивка «Змейка» на RTL (Icarus Verilog) против эталонной модели игры.
Те же сценарии, что в test_snake.py, но выполняет настоящий процессор из rtl/*.v.
Запуск (из корня проекта): python3 tests/test_snake_rtl.py [число_случайных_сценариев]
"""
import os, subprocess, sys, tempfile, time
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from assembler import assemble_file
from snake_ref import make_script, make_random_walk, make_hamilton, run_script, DIRECTED

OUT = os.path.join(ROOT, "sim", "out")


def build():
    os.makedirs(OUT, exist_ok=True)
    srcs = [os.path.join(ROOT, "rtl", f) for f in sorted(os.listdir(os.path.join(ROOT, "rtl"))) if f.endswith(".v")]
    vvp = os.path.join(OUT, "tb_snake_test.vvp")
    subprocess.run(["iverilog", "-g2012", "-o", vvp, os.path.join(ROOT, "tb", "tb_snake_test.v")] + srcs,
                   check=True, cwd=ROOT)
    return vvp


def run_rtl(vvp, syms, keys_list, tag):
    with tempfile.NamedTemporaryFile("w", suffix=".hex", delete=False, dir=OUT) as f:
        f.write("\n".join("%02x" % k for k in keys_list) + "\n")
        kf = f.name
    try:
        r = subprocess.run(["vvp", vvp, "+rom=asm/snake.bin", "+ram=asm/snake.data.bin", "+keyfile=" + kf,
                            "+nkeys=%d" % len(keys_list), "+stepgo=%d" % syms["stepgo"],
                            "+gameover=%d" % syms["gameover"]],
                           capture_output=True, text=True, cwd=ROOT, timeout=900)
    finally:
        os.unlink(kf)
    frames, end = [], None
    for ln in r.stdout.splitlines():
        if ln.startswith("F "):
            frames.append(int(ln[2:], 16))
        elif ln.startswith("END"):
            end = ln.split()
    return frames, end


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    asm, rom, ram = assemble_file(os.path.join(ROOT, "asm/snake.asm"))
    vvp = build()
    cases = []
    for name, seq in DIRECTED.items():
        u, fr, g = run_script(seq)
        cases.append(("направленный «%s»" % name, u, fr, g))
    for seed in range(count):
        if seed % 4 == 3:
            cases.append(("слепой игрок %d" % seed, *make_random_walk(seed, 600)))
        else:
            cases.append(("бот %d" % seed, *make_script(seed, 600, (0.0, 0.3, 1.0)[seed % 3])))
    cases.append(("игра до победы (гамильтонов цикл)", *make_hamilton()))
    bad, t0, cyc_total = 0, time.time(), 0
    for name, keys_list, frames, g in cases:
        got, end = run_rtl(vvp, asm.syms, keys_list, name)
        ok = got == frames and end is not None and end[1] == ("1" if g.over else "0")
        if end:
            cyc_total += int(end[2])
        if not ok:
            bad += 1
            print("  FAIL:", name, "конец:", end, "кадров RTL/модель:", len(got), len(frames))
            for i, (x, y) in enumerate(zip(got, frames)):
                if x != y:
                    print("    ход %d: RTL %016x  модель %016x" % (i, x, y))
                    break
        else:
            print("  ok  %-42s ходов %4d, тактов %9d" % (name, len(keys_list), int(end[2])))
    print("snake RTL: %d сценариев, %d тактов, расхождений: %d, %.0f с" % (len(cases), cyc_total, bad, time.time() - t0))
    print("RESULT:", "PASS" if bad == 0 else "FAIL")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
