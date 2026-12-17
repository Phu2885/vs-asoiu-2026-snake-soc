#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Текстовые «скриншоты» экрана игры для отчёта: бот играет через тот же мост, что и человек (tools/play.py).
Запись: docs/evidence/snake_screens.txt. Запуск из корня проекта: python3 tools/make_screens.py"""
import os, random, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools")); sys.path.insert(0, os.path.join(ROOT, "tests"))
import play
from snake_ref import SnakeRef, bot_keys

CHAR = {1: "w", 2: "a", 4: "s", 8: "d"}
vvp, prefix = play.build("snake")
sim = play.Sim(vvp, prefix, 1280)
rnd = random.Random(1)
g = SnakeRef()
shots, frame = [], 0
vram, led, tick = sim.send("."); frame += 1
shots.append(("Начало игры: змейка длиной 3 (строка 4), яблоко на матрице", vram, led, tick, frame))
anchor, last = tick, vram
want = {10: "После 10 ходов", 24: "После 24 ходов: змейка выросла, счёт на LED"}
step = 0
while step < 24:
    mask = bot_keys(g, rnd, 0.0) & 15
    low = mask & -mask
    g.step(low)
    step += 1
    first = True
    for _ in range(60):
        vram, led, tick = sim.send(CHAR.get(low, ".") if first else ".")
        frame += 1
        first = False
        if vram != last:
            anchor = tick
            break
        if ((tick - anchor) & 0xFFFF) >= 40:
            anchor = (anchor + 30) & 0xFFFF
            break
    last = vram
    if g.over:
        break
    if step in want:
        shots.append((want[step], vram, led, tick, frame))
sim.close()
with open(os.path.join(ROOT, "docs", "evidence", "snake_screens.txt"), "w", encoding="utf-8") as f:
    for title, v, l, t, fr in shots:
        f.write("### %s\n" % title)
        f.write("\n".join(play.render("snake", v, l, t, fr, ansi=False)[2:12]) + "\n")
        f.write("  LED = 0x%02X (%d), TICK = %d\n\n" % (l, l, t))
print("записано docs/evidence/snake_screens.txt;", len(shots), "кадра")
