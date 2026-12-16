#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
isa_sim.py — эталонная программная модель (ISS) 16-битной ISA курсового SoC.

Нужна для двух целей:
  * независимая проверка ассемблера и прошивок (тесты запускают собранный код на модели);
  * дифференциальное тестирование RTL: те же программы идут на Verilog-ядре, регистры и
    память сравниваются с моделью (tools/diff_test.py).
Модель написана по описанию ISA (rtl/control_unit.v, README), а не по коду RTL.

Карта адресов (как у SoC):
    0x0000..0x00FF  RAM данных 256 x 16
    0x8000          KEYS  (чтение)  бит0 вверх, бит1 влево, бит2 вниз, бит3 вправо, бит4 старт
    0x8001          TICK  (чтение)  свободный 16-битный счётчик «тиков»
    0x8002          LED   (чтение/запись) младшие 8 бит
    0x8008..0x800F  VRAM  (чтение/запись) 8 строк матрицы 8x8, младшие 8 бит, бит x = столбец x
Остальное: чтение даёт 0, запись игнорируется.
"""
import os
import sys

M16 = 0xFFFF


def sx(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


class Machine:
    def __init__(self, rom, ram_init=(), keys=0, tick_fn=None):
        self.rom = list(rom) + [0] * (4096 - len(rom))
        self.ram = [0] * 256
        for i, w in enumerate(ram_init):
            self.ram[i] = w & M16
        self.regs = [0] * 8
        self.pc = 0
        self.lfsr = 0xACE1
        self.keys = keys
        self.led = 0
        self.vram = [0] * 8
        self.cycles = 0            # такты по модели CPI: 2, для LOAD 3
        self.insns = 0
        self.tick_fn = tick_fn     # функция cycles -> значение TICK (None: cycles >> 8)

    # ---- память -----------------------------------------------------------------
    def read(self, a):
        a &= M16
        if a < 0x100:
            return self.ram[a]
        if a == 0x8000:
            return self.keys & 0x1F
        if a == 0x8001:
            return (self.tick_fn(self.cycles) if self.tick_fn else self.cycles >> 8) & M16
        if a == 0x8002:
            return self.led
        if 0x8008 <= a <= 0x800F:
            return self.vram[a - 0x8008]
        return 0

    def write(self, a, v):
        a &= M16
        v &= M16
        if a < 0x100:
            self.ram[a] = v
        elif a == 0x8002:
            self.led = v & 0xFF
        elif 0x8008 <= a <= 0x800F:
            self.vram[a - 0x8008] = v & 0xFF

    # ---- одна команда -------------------------------------------------------------
    def step(self):
        w = self.rom[self.pc]
        op = (w >> 12) & 15
        f1, f2, f3 = (w >> 9) & 7, (w >> 6) & 7, (w >> 3) & 7        # rd/rs1, rs1/rs2, rs2
        imm6 = sx(w & 0x3F, 6)
        R = self.regs
        a, b = (R[f2] if f2 else 0), (R[f3] if f3 else 0)
        npc = (self.pc + 1) & 0xFFF
        wr = None
        cyc = 2
        if op == 0:
            wr = (f1, a + b)
        elif op == 1:
            wr = (f1, a - b)
        elif op == 2:
            wr = (f1, a & b)
        elif op == 3:
            wr = (f1, a | b)
        elif op == 4:
            wr = (f1, a ^ b)
        elif op == 5:
            wr = (f1, ~a)
        elif op == 6:
            wr = (f1, a + imm6)
        elif op == 7:
            wr = (f1, w & 0x1FF)
        elif op == 8:
            wr = (f1, self.read(a + imm6))
            cyc = 3
        elif op == 9:
            self.write(a + imm6, R[f1] if f1 else 0)
        elif op == 10:
            npc = w & 0xFFF
        elif op in (11, 12, 13):
            x, y = (R[f1] if f1 else 0), (R[f2] if f2 else 0)
            take = (x == y) if op == 11 else (x != y) if op == 12 else (x < y)
            if take:
                npc = (npc + imm6) & 0xFFF
        elif op == 14:
            sh = w & 15
            wr = (f1, (a >> sh) if (w >> 5) & 1 else (a << sh))
        else:
            wr = (f1, self.lfsr)
            fb = ((self.lfsr >> 15) ^ (self.lfsr >> 13) ^ (self.lfsr >> 12) ^ (self.lfsr >> 10)) & 1
            self.lfsr = ((self.lfsr << 1) | fb) & M16
        if wr and wr[0]:
            R[wr[0]] = wr[1] & M16
        halt = (op == 10 and (w & 0xFFF) == self.pc)
        self.pc = npc
        self.cycles += cyc
        self.insns += 1
        return halt

    def run(self, max_insns=10_000_000):
        """Выполнять до HALT (JUMP на себя). Возвращает True, если остановка достигнута."""
        for _ in range(max_insns):
            if self.step():
                return True
        return False


def load_bin(path):
    import re
    words = []
    for line in open(path, encoding="utf-8"):
        line = re.sub(r"//.*", "", line).strip().replace("_", "")
        if line:
            words.append(int(line, 2))
    return words


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: isa_sim.py prog.bin [data.bin]")
    rom = load_bin(sys.argv[1])
    ram = load_bin(sys.argv[2]) if len(sys.argv) > 2 else []
    m = Machine(rom, ram)
    ok = m.run()
    print("halt:", ok, "insns:", m.insns, "cycles:", m.cycles)
    print("regs:", [hex(x) for x in m.regs])
    print("ram[0..7]:", m.ram[:8])
