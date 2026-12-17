#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка интерактивного моста tools/play.py + tb/tb_play.v в замкнутом контуре.
«Игрок» (бот из snake_ref) нажимает клавиши ЧЕРЕЗ МОСТ — по одному символу на кадр, как с клавиатуры;
после каждого замеченного на экране хода сравнивается кадр VRAM с эталонной моделью игры. Проверяются:
несколько партий подряд, конец игры (картинка «X», счёт на LED), перезапуск клавишей, непрерывность LFSR.
Запуск: python3 tests/test_bridge.py [число_партий]
"""
import os, random, sys, time
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import play
from snake_ref import SnakeRef, bot_keys

CHAR = {1: "w", 2: "a", 4: "s", 8: "d"}


def main():
    games = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    vvp, prefix = play.build("snake")
    sim = play.Sim(vvp, prefix, 1280)
    rnd = random.Random(7)
    lfsr, bad, frames_n, steps_n, t0 = None, 0, 0, 0, time.time()
    try:
        g = SnakeRef()
        lfsr = g.lfsr
        vram, led, tick = sim.send(".")
        frames_n += 1
        last, anchor = vram, tick                      # anchor — тик кадра, на котором замечен последний ход
        if vram != g.frame():
            print("FAIL: начальный кадр: RTL %016x, модель %016x" % (vram, g.frame())); bad += 1
        for game in range(games):
            noise = (0.0, 0.3, 1.0)[game % 3]
            while True:
                mask = bot_keys(g, rnd, noise) & 15
                low = mask & -mask                    # единственная клавиша, приоритет W > A > S > D
                key = CHAR.get(low, ".")
                before = g.frame()
                g.step(low)
                steps_n += 1
                first = True
                # Клавиша — на одном кадре, затем простой. Ход делается каждые 30 тиков: либо кадр меняется
                # (ход виден), либо, если змейка вошла в клетку, только что покинутую хвостом, кадр тот же
                # (ход «невидим») — тогда ход считается состоявшимся по тайм-ауту в 40 тиков от якоря.
                for _ in range(60):
                    vram, led, tick = sim.send(key if first else ".")
                    first = False
                    frames_n += 1
                    if g.over:
                        if vram == play.X_PATTERN:
                            break
                    elif vram != last:
                        anchor = tick
                        break
                    elif ((tick - anchor) & 0xFFFF) >= 40:
                        anchor = (anchor + 30) & 0xFFFF
                        break
                else:
                    print("FAIL: ход не наступил за 60 кадров"); bad += 1; raise SystemExit(1)
                if g.over:
                    break
                last = vram
                if vram != g.frame():
                    print("FAIL: партия %d, ход %d: RTL %016x, модель %016x (до хода %016x)" %
                          (game + 1, steps_n, vram, g.frame(), before))
                    bad += 1
                    raise SystemExit(1)
                if g.apple is not None and sim.apple != g.apple:
                    print("FAIL: партия %d, ход %d: яблоко в RAM[6]=%r, в модели %r" % (game + 1, steps_n, sim.apple, g.apple))
                    bad += 1
                    raise SystemExit(1)
                if led != len(g.cells) - 3:
                    print("FAIL: LED %d, ожидалось %d" % (led, len(g.cells) - 3)); bad += 1
            # конец игры: мигание, затем «X»; счёт на LED сохраняется
            if vram != play.X_PATTERN:
                print("FAIL: картинка «X» не появилась"); bad += 1
            score = len(g.cells) - 3 + (1 if g.reason == "body" else 0)   # при ударе о тело модель уже убрала хвост
            if led != score:
                print("FAIL: на экране конца игры LED=%d, ожидалось %d" % (led, score)); bad += 1
            print("  партия %d: %3d ходов, длина %2d, причина конца: %s, X на экране, LED=%d" %
                  (game + 1, steps_n, len(g.cells), g.reason, led))
            # перезапуск: пробел на одном кадре -> новая партия, LFSR продолжается с прежнего места
            g = SnakeRef(lfsr)
            vram, led, tick = sim.send(" ")
            frames_n += 1
            for _ in range(5):
                if vram == g.frame():
                    break
                vram, led, tick = sim.send(".")
                frames_n += 1
            if vram != g.frame():
                print("FAIL: кадр новой партии: RTL %016x, модель %016x" % (vram, g.frame())); bad += 1
            last, anchor = vram, tick
            steps_n = 0
    finally:
        sim.close()
    print("мост: %d партий, %d кадров, расхождений: %d, %.1f с" % (games, frames_n, bad, time.time() - t0))
    print("RESULT:", "PASS" if bad == 0 else "FAIL")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
