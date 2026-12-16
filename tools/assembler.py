#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
assembler.py — двухпроходный ассемблер для 16-битной ISA курсового SoC.

Запуск:   python3 tools/assembler.py asm/gcd.asm            -> asm/gcd.bin, .hex, .lst
          python3 tools/assembler.py asm/snake.asm -o build/snake

Выходные файлы (совместимы с $readmemb / $readmemh):
    <имя>.bin       образ ROM: слово 16 бит двоичными цифрами + комментарий
    <имя>.hex       то же шестнадцатеричными
    <имя>.lst       листинг: адрес, код, исходная строка
    <имя>.data.bin  начальное содержимое RAM (секция .data), если она есть
    <имя>.data.hex

ISA (подробнее в rtl/control_unit.v и README.md):
    ADD/SUB/AND/OR/XOR rd, rs1, rs2        NOT rd, rs1
    ADDI rd, rs1, imm6 (-32..31)           LDI rd, imm9 (0..511)
    LOAD rd, [rs1 + imm6]                  STORE rd, [rs1 + imm6]
    JUMP addr12                            BEQ/BNE/BLTU rs1, rs2, метка (±32 слова)
    SHL/SHR rd, rs1, n (0..15)             RAND rd  (кастомная, аппаратный LFSR16)

Возможности ассемблера:
  * метки, комментарии (; // #), удаление пустых строк и мусора;
  * директивы: .text .data .equ .word .space;
  * выражения: числа 10/0x/0b, 'c', символы, + - * / << >> & | ~ ( ), текущий адрес «$»;
  * макросы:   .macro ИМЯ арг1, арг2 ... .endm   (параметры \\арг, уникальные метки \\@);
  * псевдокоманды: NOP MOV CLR INC DEC LI HALT BEQZ BNEZ BGTU BGEU BLEU
                   и «длинные» переходы BEQL BNEL BLTUL (дальше ±32 слов).
"""
import argparse
import re
import sys

REG = {"r%d" % i: i for i in range(8)}

OP = {"ADD": 0x0, "SUB": 0x1, "AND": 0x2, "OR": 0x3, "XOR": 0x4, "NOT": 0x5,
      "ADDI": 0x6, "LDI": 0x7, "LOAD": 0x8, "STORE": 0x9, "JUMP": 0xA,
      "BEQ": 0xB, "BNE": 0xC, "BLTU": 0xD, "SHIFT": 0xE, "RAND": 0xF}


class AsmError(Exception):
    pass


def split_args(s):
    """Разбить операнды по запятым вне квадратных/круглых скобок."""
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch in "[(":
            depth += 1
        elif ch in "])":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def strip_comment(line):
    """Убрать комментарий (; // #), не трогая символ ; внутри 'c'."""
    out, i, n = "", 0, len(line)
    while i < n:
        c = line[i]
        if c == "'" and i + 2 < n and line[i + 2] == "'":
            out += line[i:i + 3]
            i += 3
            continue
        if c in ";#" or line.startswith("//", i):
            break
        out += c
        i += 1
    return out.strip()


class Assembler:
    def __init__(self):
        self.syms = {}
        self.items = []          # (section, addr, kind, payload, loc)
        self.macros = {}
        self.macro_uid = 0

    # ------------------------------------------------------------------ выражения
    def eval(self, expr, pc=None, allow_undef=False):
        e = expr.strip()
        if not e:
            raise AsmError("пустое выражение")
        e = re.sub(r"'(.)'", lambda m: str(ord(m.group(1))), e)
        e = re.sub(r"0[xX][0-9a-fA-F]+|0[bB][01]+", lambda m: str(int(m.group(0), 0)), e)

        def sym(m):
            name = m.group(0)
            if name == "$":
                if pc is None:
                    raise AsmError("«$» здесь недоступен")
                return str(pc)
            if name in self.syms:
                return str(self.syms[name])
            if allow_undef:
                raise KeyError(name)
            raise AsmError("неизвестный символ '%s'" % name)

        e = re.sub(r"\$|\b[A-Za-z_.][A-Za-z_0-9.]*\b", sym, e)
        if not re.fullmatch(r"[0-9+\-*/<>&|~() ]*", e):
            raise AsmError("недопустимые символы в выражении '%s'" % expr)
        try:
            return int(eval(e.replace("/", "//"), {"__builtins__": {}}, {}))
        except Exception:
            raise AsmError("не могу вычислить выражение '%s'" % expr)

    def reg(self, s):
        k = s.strip().lower()
        if k not in REG:
            raise AsmError("неизвестный регистр '%s' (допустимы r0..r7)" % s.strip())
        return REG[k]

    # ------------------------------------------------------------------ макросы
    def expand_macros(self, lines):
        """lines: список (номер, текст) -> список (номер, текст) без макросов."""
        out, i = [], 0
        while i < len(lines):
            no, raw = lines[i]
            t = strip_comment(raw)
            m = re.match(r"\.macro\s+([A-Za-z_][A-Za-z_0-9]*)\s*(.*)$", t, re.I)
            if m:
                name = m.group(1).upper()
                params = [p.strip() for p in m.group(2).split(",") if p.strip()]
                body, i = [], i + 1
                while i < len(lines) and not re.match(r"\.endm\b", strip_comment(lines[i][1]), re.I):
                    body.append(lines[i])
                    i += 1
                if i >= len(lines):
                    raise AsmError("строка %d: .macro %s без .endm" % (no, name))
                if name in self.macros:
                    raise AsmError("строка %d: макрос %s определён повторно" % (no, name))
                self.macros[name] = (params, body)
                i += 1
                continue
            out.append((no, raw))
            i += 1
        # подстановка вызовов (в т.ч. вложенных)
        for _ in range(12):
            changed, res = False, []
            for no, raw in out:
                t = strip_comment(raw)
                head = re.match(r"((?:[A-Za-z_.][A-Za-z_0-9.]*\s*:\s*)*)([A-Za-z_][A-Za-z_0-9]*)\b\s*(.*)$", t)
                if head and head.group(2).upper() in self.macros:
                    name = head.group(2).upper()
                    params, body = self.macros[name]
                    args = split_args(head.group(3))
                    if len(args) != len(params):
                        raise AsmError("строка %d: макрос %s ждёт %d аргумент(ов), дано %d"
                                       % (no, name, len(params), len(args)))
                    self.macro_uid += 1
                    if head.group(1).strip():
                        res.append((no, head.group(1)))        # метки перед вызовом
                    for bno, braw in body:
                        s = braw
                        for p, a in zip(params, args):
                            s = re.sub(r"\\" + re.escape(p) + r"\b", a.replace("\\", "\\\\"), s)
                        s = s.replace("\\@", "_m%d" % self.macro_uid)
                        res.append((no, s))
                    changed = True
                else:
                    res.append((no, raw))
            out = res
            if not changed:
                return out
        raise AsmError("слишком глубокая вложенность макросов")

    # ------------------------------------------------------------------ проход 1
    def parse(self, text):
        lines = [(n, l) for n, l in enumerate(text.splitlines(), 1)]
        lines = self.expand_macros(lines)
        section = "text"
        pc = {"text": 0, "data": 0}
        for no, raw in lines:
            line = strip_comment(raw)
            loc = (no, raw.strip())
            try:
                while True:
                    m = re.match(r"([A-Za-z_.][A-Za-z_0-9.]*)\s*:\s*(.*)$", line)
                    if not m:
                        break
                    name = m.group(1)
                    if name in self.syms:
                        raise AsmError("метка/символ '%s' определён повторно" % name)
                    self.syms[name] = pc[section]
                    line = m.group(2).strip()
                if not line:
                    continue
                parts = line.split(None, 1)
                mn = parts[0].upper()
                args = split_args(parts[1]) if len(parts) > 1 else []

                if mn == ".TEXT":
                    section = "text"
                    continue
                if mn == ".DATA":
                    section = "data"
                    continue
                if mn == ".EQU":
                    if len(args) != 2:
                        raise AsmError(".equ ИМЯ, значение")
                    if args[0] in self.syms:
                        raise AsmError("символ '%s' определён повторно" % args[0])
                    self.syms[args[0]] = self.eval(args[1], pc=pc[section])
                    continue
                if mn == ".WORD":
                    for a in args:
                        self.items.append((section, pc[section], "word", a, loc))
                        pc[section] += 1
                    continue
                if mn == ".SPACE":
                    for _ in range(self.eval(args[0])):
                        self.items.append((section, pc[section], "word", "0", loc))
                        pc[section] += 1
                    continue
                if mn.startswith("."):
                    raise AsmError("неизвестная директива '%s'" % parts[0])
                if section == "data":
                    raise AsmError("в секции .data допустимы только .word/.space/.equ")

                size = self.insn_size(mn, args, pc["text"])
                self.items.append((section, pc["text"], "insn", (mn, args), loc))
                pc["text"] += size
            except AsmError as ex:
                raise AsmError("строка %d: %s\n    %s" % (no, ex, raw.strip()))
        self.sizes = pc

    # размер команды/псевдокоманды в словах
    def insn_size(self, mn, args, pc):
        if mn == "LI":
            if len(args) != 2:
                raise AsmError("LI rd, значение")
            return len(self.li_seq(0, self.eval(args[1], pc=pc)))
        if mn in ("BGEU", "BLEU", "BEQL", "BNEL"):
            return 2
        if mn == "BLTUL":
            return 3
        return 1

    @staticmethod
    def li_seq(rd, v):
        """Последовательность (опкод-имя, поля) для загрузки 16-битной константы."""
        v &= 0xFFFF
        sv = v - 0x10000 if v & 0x8000 else v
        if 0 <= v <= 511:
            return [("LDI", rd, v)]
        if -32 <= sv < 0:
            return [("ADDI", rd, 0, sv)]
        seq = [("LDI", rd, v >> 7), ("SHL", rd, rd, 7)]
        rest = v & 0x7F
        while rest:
            step = min(rest, 31)
            seq.append(("ADDI", rd, rd, step))
            rest -= step
        return seq

    # ------------------------------------------------------------------ кодирование
    @staticmethod
    def fit(v, lo, hi, what):
        if not lo <= v <= hi:
            raise AsmError("%s = %d вне диапазона %d..%d" % (what, v, lo, hi))
        return v

    def mem_operand(self, s):
        m = re.fullmatch(r"\[\s*([A-Za-z0-9_]+)\s*(?:([+-])\s*(.+?))?\s*\]", s.strip())
        if not m:
            raise AsmError("ожидалось [rs1 + смещение], получено '%s'" % s)
        rs1 = self.reg(m.group(1))
        off = 0
        if m.group(2):
            off = self.eval(m.group(3))
            if m.group(2) == "-":
                off = -off
        return rs1, self.fit(off, -32, 31, "смещение")

    def r_type(self, op, rd, a, b):
        return (OP[op] << 12) | (rd << 9) | (a << 6) | (b << 3)

    def enc(self, mn, args, pc):
        """Кодирует одну базовую команду -> слово. args — строки (или int-цели переходов)."""
        n = len(args)

        def need(k):
            if n != k:
                raise AsmError("%s: операндов %d, ожидалось %d" % (mn, n, k))

        def target(a):
            return a if isinstance(a, int) else self.eval(a, pc=pc)

        if mn in ("ADD", "SUB", "AND", "OR", "XOR"):
            need(3)
            return self.r_type(mn, self.reg(args[0]), self.reg(args[1]), self.reg(args[2]))
        if mn == "NOT":
            need(2)
            return self.r_type(mn, self.reg(args[0]), self.reg(args[1]), 0)
        if mn == "ADDI":
            need(3)
            imm = self.fit(self.eval(args[2], pc=pc), -32, 31, "ADDI imm6")
            return (OP[mn] << 12) | (self.reg(args[0]) << 9) | (self.reg(args[1]) << 6) | (imm & 0x3F)
        if mn == "LDI":
            need(2)
            imm = self.fit(self.eval(args[1], pc=pc), 0, 511, "LDI imm9")
            return (OP[mn] << 12) | (self.reg(args[0]) << 9) | imm
        if mn in ("LOAD", "STORE"):
            need(2)
            rs1, off = self.mem_operand(args[1])
            return (OP[mn] << 12) | (self.reg(args[0]) << 9) | (rs1 << 6) | (off & 0x3F)
        if mn == "JUMP":
            need(1)
            return (OP[mn] << 12) | self.fit(target(args[0]), 0, 4095, "адрес перехода")
        if mn in ("BEQ", "BNE", "BLTU"):
            need(3)
            off = self.fit(target(args[2]) - (pc + 1), -32, 31,
                           "смещение ветвления (для дальних переходов используйте BEQL/BNEL/BLTUL)")
            return (OP[mn] << 12) | (self.reg(args[0]) << 9) | (self.reg(args[1]) << 6) | (off & 0x3F)
        if mn in ("SHL", "SHR"):
            need(3)
            sh = self.fit(self.eval(args[2], pc=pc), 0, 15, "величина сдвига")
            d = 1 if mn == "SHR" else 0
            return (OP["SHIFT"] << 12) | (self.reg(args[0]) << 9) | (self.reg(args[1]) << 6) | (d << 5) | sh
        if mn == "RAND":
            need(1)
            return (OP[mn] << 12) | (self.reg(args[0]) << 9)
        raise AsmError("неизвестная команда '%s'" % mn)

    def expand(self, mn, args, pc):
        """Псевдокоманды -> список (мнемоника, аргументы) базовых команд."""
        a = args

        def need(k):
            if len(a) != k:
                raise AsmError("%s: операндов %d, ожидалось %d" % (mn, len(a), k))

        if mn == "NOP":
            need(0); return [("ADD", ["r0", "r0", "r0"])]
        if mn == "MOV":
            need(2); return [("ADD", [a[0], a[1], "r0"])]
        if mn == "CLR":
            need(1); return [("ADD", [a[0], "r0", "r0"])]
        if mn == "INC":
            need(1); return [("ADDI", [a[0], a[0], "1"])]
        if mn == "DEC":
            need(1); return [("ADDI", [a[0], a[0], "-1"])]
        if mn == "HALT":
            need(0); return [("JUMP", [pc])]
        if mn == "BEQZ":
            need(2); return [("BEQ", [a[0], "r0", a[1]])]
        if mn == "BNEZ":
            need(2); return [("BNE", [a[0], "r0", a[1]])]
        if mn == "BGTU":                       # a > b  <=>  b < a
            need(3); return [("BLTU", [a[1], a[0], a[2]])]
        if mn == "BGEU":                       # a >= b: не (a < b)
            need(3); return [("BLTU", [a[0], a[1], pc + 2]), ("JUMP", [a[2]])]
        if mn == "BLEU":                       # a <= b  <=>  b >= a
            need(3); return [("BLTU", [a[1], a[0], pc + 2]), ("JUMP", [a[2]])]
        if mn == "BEQL":                       # дальний BEQ
            need(3); return [("BNE", [a[0], a[1], pc + 2]), ("JUMP", [a[2]])]
        if mn == "BNEL":
            need(3); return [("BEQ", [a[0], a[1], pc + 2]), ("JUMP", [a[2]])]
        if mn == "BLTUL":                      # дальний BLTU
            need(3); return [("BLTU", [a[0], a[1], pc + 2]), ("JUMP", [pc + 3]), ("JUMP", [a[2]])]
        if mn == "LI":
            need(2)
            out = []
            for s in self.li_seq(self.reg(a[0]), self.eval(a[1], pc=pc)):
                if s[0] == "LDI":
                    out.append(("LDI", ["r%d" % s[1], str(s[2])]))
                elif s[0] == "SHL":
                    out.append(("SHL", ["r%d" % s[1], "r%d" % s[2], str(s[3])]))
                else:
                    out.append(("ADDI", ["r%d" % s[1], "r%d" % s[2], str(s[3])]))
            return out
        return [(mn, a)]

    # ------------------------------------------------------------------ проход 2
    def assemble(self):
        rom, ram, lst_rom, lst_ram = [], [], [], []
        for section, addr, kind, payload, loc in self.items:
            no, src = loc
            try:
                if kind == "word":
                    words = [self.eval(payload, pc=addr) & 0xFFFF]
                    notes = [src]
                else:
                    mn, args = payload
                    seq = self.expand(mn, args, addr)
                    words, notes = [], []
                    for k, (m, a) in enumerate(seq):
                        words.append(self.enc(m, a, addr + k))
                        notes.append(src if k == 0 else "")
                target = rom if section == "text" else ram
                for k, w in enumerate(words):
                    if len(target) != addr + k:
                        raise AsmError("внутренняя ошибка адресации")
                    target.append(w)
                    (lst_rom if section == "text" else lst_ram).append((addr + k, w, notes[k]))
            except AsmError as ex:
                raise AsmError("строка %d: %s\n    %s" % (no, ex, src))
        return rom, ram, lst_rom, lst_ram


# ---------------------------------------------------------------------- вывод
def mnemonic(w, addr):
    """Независимая мини-расшифровка для комментариев в .bin/.lst (не используется при кодировании)."""
    op, rd, rs1, rs2 = (w >> 12) & 15, (w >> 9) & 7, (w >> 6) & 7, (w >> 3) & 7
    s6 = (w & 0x3F) - 64 if w & 0x20 else (w & 0x3F)
    if op <= 4:
        return "%-5s r%d,r%d,r%d" % (("ADD", "SUB", "AND", "OR", "XOR")[op], rd, rs1, rs2)
    return {5: "NOT   r%d,r%d" % (rd, rs1),
            6: "ADDI  r%d,r%d,%d" % (rd, rs1, s6),
            7: "LDI   r%d,%d" % (rd, w & 0x1FF),
            8: "LOAD  r%d,[r%d%+d]" % (rd, rs1, s6),
            9: "STORE r%d,[r%d%+d]" % (rd, rs1, s6),
            10: "JUMP  %d" % (w & 0xFFF),
            11: "BEQ   r%d,r%d,->%d" % (rd, rs1, addr + 1 + s6),
            12: "BNE   r%d,r%d,->%d" % (rd, rs1, addr + 1 + s6),
            13: "BLTU  r%d,r%d,->%d" % (rd, rs1, addr + 1 + s6),
            14: "%s   r%d,r%d,%d" % ("SHR" if (w >> 5) & 1 else "SHL", rd, rs1, w & 15),
            15: "RAND  r%d" % rd}[op]


def bits(w):
    b = "{:016b}".format(w)
    return "%s_%s_%s_%s" % (b[:4], b[4:8], b[8:12], b[12:])


def write_outputs(prefix, rom, ram, lst_rom, lst_ram):
    with open(prefix + ".bin", "w", encoding="utf-8") as f:
        f.write("// %s.bin — образ ROM, сгенерирован tools/assembler.py ($readmemb)\n" % prefix.split("/")[-1])
        for a, w, _ in lst_rom:
            f.write("%s   // %03X: %s\n" % (bits(w), a, mnemonic(w, a)))
    with open(prefix + ".hex", "w", encoding="utf-8") as f:
        f.write("".join("%04x\n" % w for w in rom))
    with open(prefix + ".lst", "w", encoding="utf-8") as f:
        for a, w, src in lst_rom:
            f.write("T %03X: %04X  %-22s %s\n" % (a, w, mnemonic(w, a), src))
        for a, w, src in lst_ram:
            f.write("D %03X: %04X  %-22s %s\n" % (a, w, "", src))
    if ram:
        with open(prefix + ".data.bin", "w", encoding="utf-8") as f:
            f.write("// %s.data.bin — начальное содержимое RAM (секция .data), $readmemb\n" % prefix.split("/")[-1])
            for a, w, src in lst_ram:
                f.write("%s   // [%d] %s\n" % (bits(w), a, src))
        with open(prefix + ".data.hex", "w", encoding="utf-8") as f:
            f.write("".join("%04x\n" % w for w in ram))


def assemble_file(path, prefix=None, quiet=False):
    asm = Assembler()
    asm.parse(open(path, encoding="utf-8").read())
    rom, ram, lst_rom, lst_ram = asm.assemble()
    if prefix:
        write_outputs(prefix, rom, ram, lst_rom, lst_ram)
    return asm, rom, ram


def main():
    ap = argparse.ArgumentParser(description="Ассемблер 16-битной ISA курсового SoC")
    ap.add_argument("source")
    ap.add_argument("-o", "--out", help="префикс выходных файлов (по умолчанию — имя исходника без расширения)")
    args = ap.parse_args()
    prefix = args.out or re.sub(r"\.[^./]*$", "", args.source)
    try:
        asm, rom, ram = assemble_file(args.source, prefix)
    except AsmError as ex:
        print("ОШИБКА:", ex, file=sys.stderr)
        sys.exit(1)
    msg = "%s.bin: %d слов кода" % (prefix, len(rom))
    if ram:
        msg += ", %d слов данных (%s.data.bin)" % (len(ram), prefix)
    print(msg)


if __name__ == "__main__":
    main()
