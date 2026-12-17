#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
play_gui.py — графический режим интерактивного моста: окно pygame вместо терминала (оценка 5).

Запуск (из корня проекта; один раз:  pip3 install pygame):
    python3 tools/play.py --gui              # Змейка: W A S D или стрелки, q / Esc — выход
    python3 tools/play.py washing --gui      # стиральная машина: пробел — «Старт» / «Отмена»

Это та же схема, что и в терминальном режиме (см. tools/play.py): каждый кадр (1/20 с) окно посылает
в симулятор `vvp` (tb/tb_play.v) один символ — нажатую клавишу или '.', а симулятор крутит процессор
1280 тактов и отвечает строкой «F <VRAM> <LED> <TICK>». Окно только рисует то, что процессор записал
в видеопамять и в регистр светодиодов; правил игры оно не знает. Единственная подсказка отрисовки —
яблоко: одинокая клетка без соседей по стороне подсвечивается красным (в видеопамяти яблоко и змейка
выглядят одинаково, как на настоящей одноцветной матрице); отключается ключом --mono.

Клавиши удерживаются как на геймпаде: пока клавиша нажата, на вход KEYS каждый кадр подаётся её код;
короткие нажатия (быстрее кадра) запоминаются в очереди и не теряются. Раскладка русская тоже
подходит (ц ф ы в = w a s d).
"""
import collections
import os

W, H = 560, 770
BG, PANEL, CELL_OFF = (15, 17, 23), (26, 30, 40), (38, 43, 56)
GREEN, RED, AMBER = (74, 222, 128), (248, 113, 113), (250, 204, 21)
TXT, DIM = (226, 232, 240), (122, 132, 152)
LED_OFF = (52, 58, 72)

CYR = {"ц": "w", "ф": "a", "ы": "s", "в": "d", "й": "q"}


# ------------------------------- клавиши -------------------------------------
def key_char(pg, ev):
    """Событие KEYDOWN -> символ протокола 'w','a','s','d',' ' или 'q' (None — клавиша не используется)."""
    k = ev.key
    table = {pg.K_w: "w", pg.K_a: "a", pg.K_s: "s", pg.K_d: "d",
             pg.K_UP: "w", pg.K_LEFT: "a", pg.K_DOWN: "s", pg.K_RIGHT: "d",
             pg.K_SPACE: " ", pg.K_RETURN: " ", pg.K_KP_ENTER: " ", pg.K_x: " ",
             pg.K_q: "q", pg.K_ESCAPE: "q"}
    if k in table:
        return table[k]
    u = (getattr(ev, "unicode", "") or "").lower()       # русская раскладка и т. п.
    return CYR.get(u)


# ------------------------------- рисование -----------------------------------
def load_font(pg, size, bold=False):
    for name in ("helveticaneue", "arial", "segoeui", "dejavusans", "liberationsans", "freesans"):
        path = pg.font.match_font(name, bold=bold)
        if path:
            return pg.font.Font(path, size)
    return pg.font.Font(None, int(size * 1.25))


def apple_cells(vram):
    """Одинокие клетки (нет лёгших рядом по стороне) — на экране Змейки это яблоко."""
    lit = {(x, y) for y in range(8) for x in range(8) if vram >> (8 * y + x) & 1}
    return {(x, y) for (x, y) in lit
            if not any((x + dx, y + dy) in lit for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))}


def text(pg, screen, font, s, pos, color=TXT, center=False):
    img = font.render(s, True, color)
    r = img.get_rect()
    if center:
        r.midtop = pos
    else:
        r.topleft = pos
    screen.blit(img, r)


def draw_leds(pg, screen, fonts, led, y, labels=None):
    text(pg, screen, fonts["small"], "LED (светодиоды), значение %d" % led, (30, y), DIM)
    for i, b in enumerate(range(7, -1, -1)):
        cx = 62 + i * 62
        on = led >> b & 1
        pg.draw.circle(screen, AMBER if on else LED_OFF, (cx, y + 52), 20)
        if on:
            pg.draw.circle(screen, (255, 235, 150), (cx - 6, y + 46), 5)
        text(pg, screen, fonts["small"], str(b), (cx, y + 78), DIM, center=True)


def draw(pg, screen, fonts, info, prog, vram, led, tick, frame, mono, apple_cell=None):
    screen.fill(BG)
    text(pg, screen, fonts["title"], info["title"], (W // 2, 18), TXT, center=True)
    text(pg, screen, fonts["small"], "16-битное ядро + MMIO, RTL в Icarus Verilog", (W // 2, 56), DIM, center=True)
    if prog == "snake":
        x0, y0, cell, gap = 62, 96, 50, 5
        side = 8 * cell + 7 * gap
        pg.draw.rect(screen, PANEL, (x0 - 14, y0 - 14, side + 28, side + 28), border_radius=16)
        game_over = vram == info["x_pattern"]
        if mono or game_over:
            apple = set()
        elif apple_cell is not None:                     # точная позиция из RAM[6] (V_APPLE)
            apple = {(apple_cell & 7, apple_cell >> 3)}
        else:                                            # запасной вариант: одинокая клетка
            apple = apple_cells(vram)
        for y in range(8):
            for x in range(8):
                on = vram >> (8 * y + x) & 1
                color = CELL_OFF
                if on:
                    color = RED if (game_over or (x, y) in apple) else GREEN
                pg.draw.rect(screen, color, (x0 + x * (cell + gap), y0 + y * (cell + gap), cell, cell), border_radius=9)
        y_led = y0 + side + 34
        note = "Конец игры: любая клавиша — заново" if game_over else "Счёт (длина − 3) на светодиодах"
        draw_leds(pg, screen, fonts, led, y_led)
        text(pg, screen, fonts["small"], note, (W // 2, y_led + 104), AMBER if game_over else DIM, center=True)
        hint = "W A S D / стрелки — ход,   q / Esc — выход"
    else:
        stages = [(0, "Набор воды"), (1, "Вращение (стирка)"), (2, "Слив"), (3, "Отжим"), (7, "Готово")]
        for i, (b, name) in enumerate(stages):
            y = 92 + i * 84
            on = led >> b & 1
            pg.draw.rect(screen, PANEL if not on else (22, 70, 52), (36, y, W - 72, 70), border_radius=14)
            pg.draw.circle(screen, AMBER if on else LED_OFF, (80, y + 35), 16)
            text(pg, screen, fonts["big"], name, (116, y + 17), TXT if on else DIM)
            text(pg, screen, fonts["small"], "LED[%d]" % b, (W - 110, y + 24), DIM)
        draw_leds(pg, screen, fonts, led, 92 + 5 * 84 + 14)
        hint = "пробел — «Старт» / «Отмена»,   q / Esc — выход"
    text(pg, screen, fonts["small"], "TICK = %d  (%.2f с модельного времени),  кадр %d" % (tick, tick / 100.0, frame),
         (W // 2, H - 64), TXT, center=True)
    text(pg, screen, fonts["small"], hint, (W // 2, H - 36), DIM, center=True)


# ------------------------------- основной цикл -------------------------------
def run(sim, info, prog, fps=20.0, mono=False, max_frames=None, events=None, shot=None):
    """Играть в окне. info: {'title', 'x_pattern'}. events — подмена pygame.event.get (для тестов).
    Возвращает {'frames', 'sent', 'last'}; shot — путь PNG для сохранения последнего кадра."""
    import pygame as pg
    pg.init()
    screen = pg.display.set_mode((W, H))
    pg.display.set_caption("SoC: " + info["title"])
    fonts = {"title": load_font(pg, 28, True), "big": load_font(pg, 26, True), "small": load_font(pg, 18)}
    clock = pg.time.Clock()
    get_events = events or pg.event.get
    queue = collections.deque(maxlen=4)
    down = {}                                            # нажатые сейчас клавиши: код -> символ протокола
    sent, frame, last, running = [], 0, (0, 0, 0), True
    try:
        while running:
            for ev in get_events():
                if ev.type == pg.QUIT:
                    running = False
                elif ev.type == pg.KEYDOWN:
                    c = key_char(pg, ev)
                    if c == "q":
                        running = False
                    elif c:
                        queue.append(c)
                        down[ev.key] = c
                elif ev.type == pg.KEYUP:
                    down.pop(ev.key, None)
            if not running:
                break
            ch = queue.popleft() if queue else (list(down.values())[-1] if down else ".")
            last = sim.send(ch)
            sent.append(ch)
            frame += 1
            draw(pg, screen, fonts, info, prog, last[0], last[1], last[2], frame, mono, getattr(sim, "apple", None))
            pg.display.flip()
            if fps > 0:
                clock.tick(fps)
            if max_frames is not None and frame >= max_frames:
                break
        if shot:
            pg.image.save(screen, shot)
    finally:
        pg.quit()
    return {"frames": frame, "sent": sent, "last": last}
