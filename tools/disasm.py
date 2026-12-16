#!/usr/bin/env python3
"""Дизассемблер .bin (формат $readmemb) -> мнемоники.

Нужен, чтобы независимо проверить ручное кодирование машинного кода: что выводит
дизассемблер, то и закодировано. Код не использует ничего из ассемблера.
Запуск:  python3 tools/disasm.py asm/gcd_machine.bin
"""
import re
import sys


def sx(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


def decode(w, addr):
    op = (w >> 12) & 0xF
    rd = (w >> 9) & 7          # также rs1 (ветвления) / данные (STORE)
    rs1 = (w >> 6) & 7
    rs2 = (w >> 3) & 7
    imm6 = sx(w & 0x3F, 6)
    if op in (0, 1, 2, 3, 4):
        n = ("ADD", "SUB", "AND", "OR", "XOR")[op]
        return f"{n:<5} r{rd},r{rs1},r{rs2}"
    if op == 5:
        return f"NOT   r{rd},r{rs1}"
    if op == 6:
        return f"ADDI  r{rd},r{rs1},{imm6}"
    if op == 7:
        return f"LDI   r{rd},{w & 0x1FF}"
    if op == 8:
        return f"LOAD  r{rd},[r{rs1}{imm6:+d}]"
    if op == 9:
        return f"STORE r{rd},[r{rs1}{imm6:+d}]"
    if op == 10:
        t = w & 0xFFF
        return f"JUMP  {t}" + ("   ; HALT" if t == addr else "")
    if op in (11, 12, 13):
        n = ("BEQ", "BNE", "BLTU")[op - 11]
        return f"{n:<5} r{rd},r{rs1},{imm6:+d}  ; -> {addr + 1 + imm6}"
    if op == 14:
        d = "SHR" if (w >> 5) & 1 else "SHL"
        return f"{d}   r{rd},r{rs1},{w & 0xF}"
    return f"RAND  r{rd}"


def main(path):
    addr = 0
    for line in open(path, encoding="utf-8"):
        line = re.sub(r"//.*", "", line).strip()
        if not line:
            continue
        bits = line.replace("_", "")
        assert re.fullmatch(r"[01]{16}", bits), f"bad word: {line!r}"
        w = int(bits, 2)
        print(f"{addr:02d}  {w:04X}  {bits[:4]} {bits[4:8]} {bits[8:12]} {bits[12:]}  {decode(w, addr)}")
        addr += 1


if __name__ == "__main__":
    main(sys.argv[1])
