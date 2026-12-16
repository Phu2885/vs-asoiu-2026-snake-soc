#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Тесты ассемблера: кодирование, макросы, псевдокоманды, ошибки. Запуск: python3 tests/test_assembler.py"""
import math, os, random, sys, unittest
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
from assembler import Assembler, AsmError
from isa_sim import Machine


def asm(src):
    a = Assembler()
    a.parse(src)
    rom, ram, _, _ = a.assemble()
    return a, rom, ram


def run(src, **kw):
    _, rom, ram = asm(src)
    m = Machine(rom, ram, **kw)
    assert m.run(100000), "программа не остановилась"
    return m


class Encoding(unittest.TestCase):
    def test_known_words(self):
        # слова выписаны вручную по описанию ISA (rtl/control_unit.v)
        cases = {
            "ADD r1, r2, r3": 0b0000_001_010_011_000,
            "SUB r7, r7, r1": 0b0001_111_111_001_000,
            "AND r1, r2, r3": 0b0010_001_010_011_000,
            "OR  r1, r2, r3": 0b0011_001_010_011_000,
            "XOR r1, r2, r3": 0b0100_001_010_011_000,
            "NOT r4, r5":     0b0101_100_101_000_000,
            "ADDI r1, r2, -1": 0b0110_001_010_111111,
            "ADDI r1, r2, 31": 0b0110_001_010_011111,
            "LDI r3, 511":    0b0111_011_111111111,
            "LOAD r1, [r2 + 5]":  0b1000_001_010_000101,
            "LOAD r1, [r2 - 2]":  0b1001_000_000_000000 ^ 0b1001_000_000_000000 | 0b1000_001_010_111110,
            "STORE r1, [r0 + 2]": 0b1001_001_000_000010,
            "JUMP 4095":      0b1010_111111111111,
            "SHL r1, r2, 15": 0b1110_001_010_0_0_1111,
            "SHR r1, r2, 3":  0b1110_001_010_1_0_0011,
            "RAND r5":        0b1111_101_000000000,
            "NOP":            0,
        }
        for src, want in cases.items():
            _, rom, _ = asm(src)
            self.assertEqual(rom, [want], src)

    def test_branch_offsets(self):
        _, rom, _ = asm("start: BEQ r1, r2, start")         # смещение -1
        self.assertEqual(rom, [0b1011_001_010_111111])
        _, rom, _ = asm("BNE r1, r2, t\n NOP\n NOP\nt: NOP")   # +2
        self.assertEqual(rom[0], 0b1100_001_010_000010)
        _, rom, _ = asm("BLTU r3, r4, t\nt: NOP")           # +0
        self.assertEqual(rom[0], 0b1101_011_100_000000)

    def test_data_equ_expressions(self):
        a, rom, ram = asm(".equ N, 3\n.data\nX: .word N*2+1, 0x10, 'A'\nY: .word X+1\n.text\nLDI r1, N+X")
        self.assertEqual(ram, [7, 16, 65, 1])
        self.assertEqual(a.syms["Y"], 3)
        self.assertEqual(rom, [0b0111_001_000000011])

    def test_comments_and_blank(self):
        _, rom, _ = asm("; c1\n// c2\n# c3\n\n  ADD r1,r1,r1 ; x\n")
        self.assertEqual(len(rom), 1)


class Pseudo(unittest.TestCase):
    def test_li_values(self):
        for v in (0, 1, 511, 512, 513, 1000, 0x7FFF, 0x8000, 0x8001, 0xFFFF, 40000, 65535, -1, -32, -33, 12345):
            m = run("LI r3, %d\nHALT" % v)
            self.assertEqual(m.regs[3], v & 0xFFFF, "LI %d" % v)

    def test_simple_pseudo(self):
        m = run("LDI r1, 5\nMOV r2, r1\nINC r2\nDEC r1\nCLR r3\nHALT")
        self.assertEqual((m.regs[1], m.regs[2], m.regs[3]), (4, 6, 0))

    def test_halt_is_self_jump(self):
        _, rom, _ = asm("NOP\nHALT")
        self.assertEqual(rom[1], 0b1010_000000000001)

    def test_conditional_pseudo_all_pairs(self):
        vals = [0, 1, 2, 7, 255, 256, 32767, 32768, 65535]
        tests = {
            "BEQZ":  lambda a, b: a == 0, "BNEZ": lambda a, b: a != 0,
            "BGTU":  lambda a, b: a > b,  "BGEU": lambda a, b: a >= b,
            "BLEU":  lambda a, b: a <= b, "BEQL": lambda a, b: a == b,
            "BNEL":  lambda a, b: a != b, "BLTUL": lambda a, b: a < b,
        }
        for name, cond in tests.items():
            two = name in ("BEQZ", "BNEZ")
            ops = "r1, yes" if two else "r1, r2, yes"
            src = "LI r1, {a}\nLI r2, {b}\n%s %s\nLDI r5, 0\nHALT\nyes: LDI r5, 1\nHALT" % (name, ops)
            for a in vals:
                for b in vals:
                    m = run(src.format(a=a, b=b))
                    self.assertEqual(m.regs[5], int(cond(a, b)), "%s %d,%d" % (name, a, b))

    def test_long_branch_reaches_far(self):
        body = "NOP\n" * 200
        src = "LDI r1, 1\nLDI r2, 1\nBEQL r1, r2, far\nLDI r5, 7\nHALT\n" + body + "far: LDI r5, 9\nHALT"
        self.assertEqual(run(src).regs[5], 9)
        with self.assertRaises(AsmError):
            asm("BEQ r1, r2, far\n" + body + "far: NOP")


class Macros(unittest.TestCase):
    def test_macro_params_and_unique_labels(self):
        src = """
        .macro ABS_DIFF d, a, b
            BLTU \\a, \\b, lt\\@
            SUB \\d, \\a, \\b
            JUMP end\\@
        lt\\@: SUB \\d, \\b, \\a
        end\\@:
        .endm
        LDI r1, 10
        LDI r2, 25
        ABS_DIFF r3, r1, r2
        ABS_DIFF r4, r2, r1
        HALT
        """
        m = run(src)
        self.assertEqual((m.regs[3], m.regs[4]), (15, 15))

    def test_nested_macro(self):
        src = ".macro TWICE r\nADD \\r, \\r, \\r\n.endm\n.macro FOUR r\nTWICE \\r\nTWICE \\r\n.endm\nLDI r1, 3\nFOUR r1\nHALT"
        self.assertEqual(run(src).regs[1], 12)


class Errors(unittest.TestCase):
    def bad(self, src, frag):
        with self.assertRaises(AsmError) as cm:
            asm(src)
        self.assertIn(frag, str(cm.exception))
        return str(cm.exception)

    def test_errors(self):
        self.bad("ADD r1, r2, r9", "регистр")
        self.bad("FOO r1", "неизвестная команда")
        self.bad("ADD r1, r2", "операндов")
        self.bad("ADDI r1, r2, 32", "вне диапазона")
        self.bad("LDI r1, 512", "вне диапазона")
        self.bad("LDI r1, -1", "вне диапазона")
        self.bad("SHL r1, r2, 16", "вне диапазона")
        self.bad("LOAD r1, [r2 + 40]", "вне диапазона")
        self.bad("JUMP nowhere", "неизвестный символ")
        self.bad("x: NOP\nx: NOP", "повторно")
        self.bad(".data\nADD r1,r1,r1", "секции .data")
        self.bad(".macro M a\nNOP", "без .endm")
        self.bad(".macro M a\nNOP\n.endm\nM", "ждёт 1")
        msg = self.bad("NOP\nNOP\nADD r1, r2, r9", "строка 3")
        self.assertIn("ADD r1, r2, r9", msg)

    def test_branch_out_of_range(self):
        self.bad("BEQ r1, r2, far\n" + "NOP\n" * 40 + "far: NOP", "BEQL")


class Programs(unittest.TestCase):
    def test_gcd_on_model(self):
        from isa_sim import load_bin
        a, rom, ram = asm(open(os.path.join(ROOT, "asm/gcd.asm"), encoding="utf-8").read())
        rnd = random.Random(7)
        pairs = [(0, 0), (0, 7), (7, 0), (12, 18), (65535, 1), (60000, 40000)] + \
                [(rnd.randrange(65536), rnd.randrange(65536)) for _ in range(40)]
        for x, y in pairs:
            m = Machine(rom, [x, y, 0xFFFF])
            self.assertTrue(m.run(3_000_000))
            self.assertEqual(m.ram[2], math.gcd(x, y), (x, y))


if __name__ == "__main__":
    unittest.main(verbosity=1)
