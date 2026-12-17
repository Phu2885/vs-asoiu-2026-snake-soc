#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка графического режима моста (tools/play_gui.py) без реального дисплея (SDL_VIDEODRIVER=dummy).

Что проверяется:
  1. разбор клавиш терминала, в том числе русская раскладка и стрелки;
  2. окно: нажатия (в т.ч. удержание клавиши, короткое нажатие, русская «ф»), выход по q — в симулятор
     уходит ровно ожидаемая последовательность символов; тот же ввод через --keys даёт тот же кадр;
  3. подсветка яблока (одиночная клетка) и картинка «X» в конце игры, снимки окна в PNG;
  4. стиральная машина в окне: пробел запускает цикл, горит этап «налив».
Запуск: python3 tests/test_gui.py [папка_для_снимков]
"""
import os, sys
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import pygame as pg
import play, play_gui

fails = []


def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + ((" — " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(name)


def scripted(plan):
    """plan: {номер_кадра: [события]}; возвращает замену pygame.event.get."""
    state = {"n": 0}

    def get():
        evs = plan.get(state["n"], [])
        state["n"] += 1
        return list(evs)
    return get


def kd(key, uni=""):
    return pg.event.Event(pg.KEYDOWN, key=key, unicode=uni)


def ku(key):
    return pg.event.Event(pg.KEYUP, key=key)


def new_sim(prog):
    vvp, prefix = play.build(prog)
    return play.Sim(vvp, prefix, 1280)


def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "sim", "out")
    os.makedirs(outdir, exist_ok=True)
    info = dict(title="ЗМЕЙКА", x_pattern=play.X_PATTERN)

    # 1. клавиши терминала
    check("терминал: латиница и пробел", play.parse_keys(b"wasd q") == ["w", "a", "s", "d", " ", "q"])
    check("терминал: русская раскладка", play.parse_keys("цфыв".encode()) == ["w", "a", "s", "d"])
    check("терминал: стрелки", play.parse_keys(b"\x1b[A\x1b[B\x1b[C\x1b[D") == ["w", "s", "d", "a"])
    check("терминал: Esc и Ctrl-C = выход", play.parse_keys(b"\x1b") == ["q"] and play.parse_keys(b"\x03") == ["q"])

    # 2. окно: ввод
    plan = {
        2: [kd(pg.K_s, "s")],            # нажали S и держим
        6: [ku(pg.K_s)],                  # отпустили на кадре 6
        8: [kd(pg.K_a, "a"), ku(pg.K_a)],  # короткое нажатие A (нажато и отпущено в один кадр)
        10: [kd(pg.K_UP)],                # стрелка вверх (unicode пуст)
        11: [ku(pg.K_UP)],
        12: [kd(pg.K_UNKNOWN, "ы"), ku(pg.K_UNKNOWN)],   # русская «ы» = S
        14: [kd(pg.K_q, "q")],            # выход
    }
    sim = new_sim("snake")
    try:
        res = play_gui.run(sim, info, "snake", fps=0, events=scripted(plan), shot=os.path.join(outdir, "gui_snake_probe.png"))
    finally:
        sim.close()
    # кадры: 0,1 — пусто; на кадре 2 нажали S -> queue 's' (кадр 2), затем держим до отпускания на кадре 6
    exp = [".", ".", "s", "s", "s", "s", ".", ".", "a", ".", "w", ".", "s", "."]
    # на кадре 6 клавиша уже отпущена; кадры 2..5 = 's' (1 из очереди + 3 удержания)
    check("окно: последовательность символов", res["sent"] == exp, "%s" % "".join(res["sent"]))
    check("окно: выход по q остановил цикл на кадре 14", res["frames"] == 14, res["frames"])

    # тот же ввод через headless (--keys) даёт тот же кадр: детерминизм моста
    sim = new_sim("snake")
    try:
        last = None
        for ch in res["sent"]:
            last = sim.send(ch)
    finally:
        sim.close()
    check("окно: результат совпадает с терминальным путём", last == res["last"], "%r vs %r" % (last, res["last"]))

    # 3. яблоко и «X»
    v = 0
    for (x, y) in [(1, 4), (2, 4), (3, 4), (6, 0)]:
        v |= 1 << (8 * y + x)
    check("яблоко: одиночная клетка", play_gui.apple_cells(v) == {(6, 0)}, play_gui.apple_cells(v))
    check("яблоко: у змейки нет одиночных клеток", play_gui.apple_cells(v & ~(1 << 6)) == set())

    # яблоко рядом с головой (раньше сливалось со змейкой): с позицией из RAM оно красное, голова зелёная
    pg.init()
    scr = pg.display.set_mode((play_gui.W, play_gui.H))
    fonts = {"title": play_gui.load_font(pg, 28, True), "big": play_gui.load_font(pg, 26, True),
             "small": play_gui.load_font(pg, 18)}
    v2 = 0
    for (x, y) in [(3, 0), (3, 1), (3, 2), (3, 3)]:          # яблоко (3,0), голова (3,1), тело ниже
        v2 |= 1 << (8 * y + x)
    px = lambda x, y: tuple(scr.get_at((62 + x * 55 + 25, 96 + y * 55 + 25)))[:3]
    play_gui.draw(pg, scr, fonts, info, "snake", v2, 0, 0, 1, False, apple_cell=3)
    check("яблоко рядом с головой: красное", px(3, 0) == play_gui.RED, px(3, 0))
    check("яблоко рядом с головой: голова зелёная", px(3, 1) == play_gui.GREEN, px(3, 1))
    pg.quit()

    sim = new_sim("snake")
    try:   # партия: держим D до удара о стену; на последнем кадре снимок
        res = play_gui.run(sim, info, "snake", fps=0, max_frames=14, events=scripted({1: [kd(pg.K_d, "d")]}),
                           shot=os.path.join(outdir, "gui_snake_play.png"))
        sim.close(); sim = new_sim("snake")
        res2 = play_gui.run(sim, info, "snake", fps=0, max_frames=330, events=scripted({1: [kd(pg.K_d, "d")]}),
                            shot=os.path.join(outdir, "gui_snake_end.png"))
    finally:
        sim.close()
    check("игра до конца: на экране «X»", res2["last"][0] == play.X_PATTERN, "%016x" % res2["last"][0])

    # 4. стиральная машина
    sim = new_sim("washing")
    try:
        res = play_gui.run(sim, dict(title="СТИРАЛЬНАЯ МАШИНА", x_pattern=play.X_PATTERN), "washing", fps=0,
                           max_frames=60, events=scripted({3: [kd(pg.K_SPACE, " ")], 4: [ku(pg.K_SPACE)]}),
                           shot=os.path.join(outdir, "gui_washing.png"))
    finally:
        sim.close()
    check("стиралка в окне: горит LED налива (бит 0)", res["last"][1] & 1 == 1, "led=%02x" % res["last"][1])

    for f in ("gui_snake_probe.png", "gui_snake_play.png", "gui_snake_end.png", "gui_washing.png"):
        p = os.path.join(outdir, f)
        check("снимок окна " + f, os.path.exists(p) and os.path.getsize(p) > 3000)

    print("-----------------------------------------------------------")
    print("RESULT: " + ("FAIL (%d)" % len(fails) if fails else "PASS"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
