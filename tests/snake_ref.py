#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
snake_ref.py — эталонная модель игры «Змейка» (независимая от snake.asm) и бот.

Модель повторяет правила из asm/snake.asm на уровне ходов:
  * клетка p = y*8 + x; змейка 33,34,35, направление «вправо»; яблоко — числа LFSR16 (младшие 6 бит,
    занятая клетка отбрасывается);
  * клавиши за ход: маска KEYS (бит0 W, бит1 A, бит2 S, бит3 D); приоритет W > A > S > D; без
    направленных клавиш запрошенное направление сохраняется; разворот на 180° игнорируется;
  * удар о стену / в тело — конец игры; при обычном ходе хвост убирается ДО проверки тела.
Используется тестами: tests/test_snake.py (ISS и RTL сравниваются с этой моделью).
"""
import random

DELTA = {0: -8, 1: -1, 2: 8, 3: 1}


class Lfsr:
    def __init__(self):
        self.q = 0xACE1

    def next(self):
        v = self.q
        fb = ((v >> 15) ^ (v >> 13) ^ (v >> 12) ^ (v >> 10)) & 1
        self.q = ((v << 1) | fb) & 0xFFFF
        return v


class SnakeRef:
    def __init__(self, lfsr=None):
        self.lfsr = lfsr if lfsr is not None else Lfsr()      # LFSR аппаратный: между играми не сбрасывается
        self.cells = [33, 34, 35]          # от хвоста к голове
        self.dir = 3
        self.ndir = 3
        self.over = False
        self.reason = None                 # 'wall' / 'body' / 'win' после конца игры
        self.score = 0
        self.apple = None
        self.place_apple()

    def lit(self):
        s = set(self.cells)
        if self.apple is not None:
            s.add(self.apple)
        return s

    def place_apple(self):
        occupied = set(self.cells)
        while True:
            c = self.lfsr.next() & 63
            if c not in occupied:
                break
        self.apple = c

    def frame(self):
        rows = [0] * 8
        for p in self.lit():
            rows[p >> 3] |= 1 << (p & 7)
        return sum(r << (8 * i) for i, r in enumerate(rows))

    def step(self, keys):
        """Один ход. keys — маска KEYS, удерживаемая до хода. Возвращает False, если игра окончена."""
        k = keys & 15
        if k & 1: self.ndir = 0
        elif k & 2: self.ndir = 1
        elif k & 4: self.ndir = 2
        elif k & 8: self.ndir = 3
        if self.ndir != self.dir ^ 2:
            self.dir = self.ndir
        p = self.cells[-1]
        d = self.dir
        if (d == 0 and p < 8) or (d == 2 and p + 8 >= 64) or (d == 1 and p & 7 == 0) or (d == 3 and p & 7 == 7):
            self.over, self.reason = True, "wall"
            return False
        np_ = (p + DELTA[d]) & 0xFFFF
        if np_ == self.apple:
            self.cells.append(np_)
            self.score = len(self.cells) - 3
            if len(self.cells) == 64:
                self.over, self.reason = True, "win"
                return False
            self.apple = None
            self.place_apple()
            return True
        self.cells.pop(0)                    # хвост убирается до проверки тела
        if np_ in self.cells:
            self.over, self.reason = True, "body"
            return False
        self.cells.append(np_)
        return True


def bot_keys(g, rnd, noise=1.0):
    """Выбор клавиш для следующего хода: жадно к яблоку, обходя стены и тело; иногда шум."""
    p = g.cells[-1]
    x, y = p & 7, p >> 3
    ax, ay = g.apple & 7, g.apple >> 3
    body = set(g.cells[1:])                  # хвост за ход уйдёт
    safe = []
    for d in range(4):
        if d == g.dir ^ 2:
            continue
        nx, ny = x + (d == 3) - (d == 1), y + (d == 2) - (d == 0)
        if not (0 <= nx < 8 and 0 <= ny < 8):
            continue
        if ny * 8 + nx in body:
            continue
        safe.append((abs(nx - ax) + abs(ny - ay), d))
    safe.sort()
    r = rnd.random() / max(noise, 1e-9) if noise > 0 else 1.0
    if not safe:
        d = rnd.randrange(4)
    elif r < 0.08:
        d = rnd.choice(safe)[1]
    elif r < 0.12:
        d = g.dir ^ 2                          # попытка разворота — должна игнорироваться
    else:
        d = safe[0][1]
    mask = 1 << d
    if noise > 0 and rnd.random() < 0.1 * noise:
        mask |= rnd.randrange(32)              # лишние клавиши (приоритет и бит START)
    if noise > 0 and rnd.random() < 0.15 * noise:
        mask = 16 if rnd.random() < 0.5 else 0 # нет направленных клавиш
    return mask


def make_script(seed, max_steps, noise=1.0):
    """Сценарий нажатий и ожидаемые кадры модели: (список клавиш по ходам, кадры, модель в конце)"""
    rnd = random.Random(seed)
    g = SnakeRef()
    frames = [g.frame()]                       # кадр до первого хода
    keys_list = []
    for _ in range(max_steps):
        k = bot_keys(g, rnd, noise)
        keys_list.append(k)
        alive = g.step(k)
        frames.append(g.frame())
        if not alive:
            break
    return keys_list, frames, g


def make_random_walk(seed, max_steps):
    """Сценарий «слепого» игрока: случайные клавиши без заботы о безопасности (стены, тело, развороты)."""
    rnd = random.Random(10_000 + seed)
    g = SnakeRef()
    frames = [g.frame()]
    keys_list = []
    d = 3
    for _ in range(max_steps):
        if rnd.random() < 0.3:
            d = rnd.randrange(4)
        mask = 1 << d
        if rnd.random() < 0.05:
            mask |= rnd.randrange(32)
        if rnd.random() < 0.1:
            mask = rnd.choice([0, 16])
        keys_list.append(mask)
        alive = g.step(mask)
        frames.append(g.frame())
        if not alive:
            break
    return keys_list, frames, g


W, A, S, D = 1, 2, 4, 8


def run_script(keys_list):
    """Прогон заданной последовательности клавиш через модель (до конца игры или конца списка)."""
    g = SnakeRef()
    frames = [g.frame()]
    used = []
    for k in keys_list:
        used.append(k)
        alive = g.step(k)
        frames.append(g.frame())
        if not alive:
            break
    return used, frames, g


# Направленные сценарии: змейка стартует в (1..3, 4) и идёт вправо. Каждый ведёт в угол или к стене и
# упирается в неё — так проверяется каждая из четырёх стен и все четыре угла.
DIRECTED = {
    "левый-нижний угол, вниз":   [S, S, S, A, A, A, S],
    "левый-нижний угол, влево":  [S, S, S, A, A, A, A],
    "правый-нижний угол, вниз":  [D, D, D, D, S, S, S, S],
    "правый-нижний угол, вправо": [D, D, D, D, S, S, S, D],
    "левый-верхний угол, вверх": [W, W, W, W, A, A, A, W],
    "левый-верхний угол, влево": [W, W, W, W, A, A, A, A],
    "правый-верхний угол, вверх": [W, W, W, W, D, D, D, D, W],
    "правый-верхний угол, вправо": [W, W, W, W, D, D, D, D, D],
    "стена сверху в середине":   [W, W, W, W, W],
    "стена снизу в середине":    [S, S, S, S],
    "разворот игнорируется":     [A, A, D, W, S, A, W, D, S, A],
    "лишние клавиши, приоритет": [W | S, A | D, W | A | S | D, 16, 0, S | D, 15, 31],
}


def hamilton_cycle():
    """Гамильтонов цикл по полю 8x8; столбец 0 — путь возврата. Возвращает список клеток по кругу."""
    cyc = [0]
    for y in range(8):
        xs = range(1, 8) if y % 2 == 0 else range(7, 0, -1)
        cyc += [y * 8 + x for x in xs]
    cyc += [7 * 8]                       # (0,7)
    cyc += [y * 8 for y in range(6, 0, -1)]
    return cyc


def make_hamilton(max_steps=6000):
    """Бот идёт по гамильтонову циклу — не умирает и доедает все яблоки до победы (длина 64)."""
    cyc = hamilton_cycle()
    nxt = {cyc[i]: cyc[(i + 1) % 64] for i in range(64)}
    g = SnakeRef()
    frames = [g.frame()]
    keys_list = []
    for _ in range(max_steps):
        p = g.cells[-1]
        q = nxt[p]
        k = {-8: W, -1: A, 8: S, 1: D}[q - p]
        keys_list.append(k)
        alive = g.step(k)
        frames.append(g.frame())
        if not alive:
            break
    return keys_list, frames, g
