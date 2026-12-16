#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Тесты Змейки: прошивка snake.asm на модели ISA (tools/isa_sim.py) против эталона tests/snake_ref.py.
Для каждого хода сравнивается кадр VRAM. Запуск: python3 tests/test_snake.py [число_сценариев]"""
import os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from assembler import assemble_file
from isa_sim import Machine
from snake_ref import make_script, make_random_walk, make_hamilton, run_script, DIRECTED
import time


def run_iss(rom, ram, syms, keys_list, max_insns=3_000_000):
    """Прогон на модели ISA: возвращает список кадров VRAM (кадр до хода 1, после ходов...)."""
    m = Machine(rom, ram)
    stepgo, gameover = syms["stepgo"], syms["gameover"]
    frames, n = [], 0
    m.keys = keys_list[0] if keys_list else 0
    for _ in range(max_insns):
        if m.pc == stepgo:
            frames.append(sum(v << (8 * i) for i, v in enumerate(m.vram)))   # состояние до хода n+1
            n += 1
            if n > len(keys_list):                                           # сценарий исчерпан, игра идёт
                return frames, False
            m.keys = keys_list[n] if n < len(keys_list) else 0               # клавиши следующего хода
        if m.pc == gameover:
            frames.append(sum(v << (8 * i) for i, v in enumerate(m.vram)))
            return frames, True
        m.step()
    return frames, False


def check(name, keys_list, frames, g, asm, rom, ram, stats):
    got, over = run_iss(rom, ram, asm.syms, keys_list)
    # модель: [до хода 1, после хода 1, ...]. ISS: кадр в момент stepgo каждого хода (= состояние
    # после предыдущего) и, при конце игры, кадр на метке gameover (= после последнего хода).
    exp = frames
    ok = (got == exp) and (over == g.over)
    if not ok:
        for i, (x, y) in enumerate(zip(got, exp)):
            if x != y:
                print("  %s: расхождение на ходу %d: ISS %016x  модель %016x" % (name, i, x, y))
                break
        else:
            print("  %s: разная длина (ISS %d, модель %d), over ISS=%s модель=%s" % (name, len(got), len(exp), over, g.over))
    for fr in got[:-1]:
        assert bin(fr).count("1") >= 4, "на экране слишком мало клеток: %016x" % fr
    stats["steps"] += len(keys_list)
    stats["maxlen"] = max(stats["maxlen"], len(g.cells))
    stats["reasons"][g.reason] = stats["reasons"].get(g.reason, 0) + 1
    return ok


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    asm, rom, ram = assemble_file(os.path.join(ROOT, "asm/snake.asm"))
    stats = {"steps": 0, "maxlen": 3, "reasons": {}}
    bad, t0 = 0, time.time()
    # 1) направленные сценарии: каждая стена, каждый угол, развороты, лишние клавиши
    for name, seq in DIRECTED.items():
        used, frames, g = run_script(seq)
        bad += not check("направленный «%s»" % name, used, frames, g, asm, rom, ram, stats)
    # 2) случайные игры: бот (разный уровень шума) и «слепой» игрок
    for seed in range(count):
        if seed % 4 == 3:
            keys_list, frames, g = make_random_walk(seed, 600)
        else:
            keys_list, frames, g = make_script(seed, 600, (0.0, 0.3, 1.0)[seed % 3])
        bad += not check("сценарий %d" % seed, keys_list, frames, g, asm, rom, ram, stats)
    # 3) длинная игра до победы: бот идёт по гамильтонову циклу; кольцевой буфер оборачивается много раз
    keys_list, frames, g = make_hamilton()
    ok = check("игра до победы", keys_list, frames, g, asm, rom, ram, stats)
    ok = ok and g.reason == "win" and len(g.cells) == 64
    bad += not ok
    print("snake: %d направленных + %d случайных сценариев + игра до победы (%d ходов); всего ходов %d, "
          "максимум длины %d, причины конца игры %s; расхождений: %d; %.0f с" %
          (len(DIRECTED), count, len(keys_list), stats["steps"], stats["maxlen"], stats["reasons"], bad, time.time() - t0))
    print("RESULT:", "PASS" if bad == 0 else "FAIL")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
