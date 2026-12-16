#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
diff_test.py — дифференциальный тест: случайные программы выполняются на RTL (Icarus Verilog)
и на эталонной модели tools/isa_sim.py; сравниваются регистры, вся RAM, LED, кадр VRAM
и число тактов (CPI 2 / 3 для LOAD).

Запуск:  python3 tools/diff_test.py [число_программ] [зерно]      (из корня проекта)
Требуется iverilog/vvp в PATH. Программы строятся ассемблером tools/assembler.py.
"""
import os, random, re, subprocess, sys, tempfile
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
from assembler import Assembler, write_outputs
from isa_sim import Machine

ALU3 = ["ADD", "SUB", "AND", "OR", "XOR"]


def rnd_prog(rnd):
    """Случайная программа без обращений к TICK/KEYS. r6 = 0x8000 (база MMIO), r7 = 64 (база RAM)."""
    L = ["LI r6, 0x8000", "LI r7, 64"]
    for r in range(1, 6):
        L.append("LI r%d, %d" % (r, rnd.choice([0, 1, 2, 255, 511, 0x7FFF, 0x8000, 0xFFFF, rnd.randrange(65536)])))
    n = rnd.randrange(40, 120)
    lab = 0
    pending = []                       # (метка, возраст): ставятся позже, прыжки только вперёд
    for i in range(n):
        pending = [(nm, age + 1) for nm, age in pending]
        while pending and (pending[0][1] > 8 or rnd.random() < 0.3):
            L.append(pending.pop(0)[0] + ":")
        reg = lambda: "r%d" % rnd.randrange(8)
        dst = lambda: "r%d" % rnd.choice([0, 1, 2, 3, 4, 5, 1, 2, 3, 4, 5])
        k = rnd.random()
        if k < 0.30:
            L.append("%s %s, %s, %s" % (rnd.choice(ALU3), dst(), reg(), reg()))
        elif k < 0.36:
            L.append("NOT %s, %s" % (dst(), reg()))
        elif k < 0.46:
            L.append("ADDI %s, %s, %d" % (dst(), reg(), rnd.randrange(-32, 32)))
        elif k < 0.52:
            L.append("LDI %s, %d" % (dst(), rnd.randrange(512)))
        elif k < 0.60:
            L.append("%s %s, %s, %d" % (rnd.choice(["SHL", "SHR"]), dst(), reg(), rnd.randrange(16)))
        elif k < 0.64:
            L.append("RAND %s" % dst())
        elif k < 0.74:
            L.append("STORE %s, [r7 + %d]" % (reg(), rnd.randrange(-32, 32)))
        elif k < 0.82:
            L.append("LOAD %s, [r7 + %d]" % (dst(), rnd.randrange(-32, 32)))
        elif k < 0.86:
            L.append("STORE %s, [r6 + %d]" % (reg(), rnd.choice([2, 8, 9, 10, 11, 12, 13, 14, 15, 3, 5])))
        elif k < 0.90:
            L.append("LOAD %s, [r6 + %d]" % (dst(), rnd.choice([2, 8, 9, 10, 11, 12, 13, 14, 15, 3, 4, 5, 6, 7])))
        elif k < 0.97:
            lab += 1
            name = "f%d" % lab
            L.append("%s %s, %s, %s" % (rnd.choice(["BEQ", "BNE", "BLTU", "BEQL", "BNEL", "BLTUL", "BGEU", "BLEU", "BGTU"]),
                                        reg(), reg(), name))
            pending.append((name, 0))
            L.append("ADDI r1, r1, 1")            # команда, которую ветвление может перепрыгнуть
        else:
            lab += 1
            name = "j%d" % lab
            L.append("JUMP %s" % name)
            L.append("ADD r2, r2, r2")            # недостижимая команда
            pending.append((name, 0))
    for p, _ in pending:
        L.append(p + ":")
    # маленький цикл с обратным переходом
    L += ["LDI r5, %d" % rnd.randrange(2, 9), "lp:", "ADD r1, r1, r5", "XOR r2, r2, r1",
          "ADDI r5, r5, -1", "BNE r5, r0, lp", "HALT"]
    return "\n".join(L) + "\n"


def parse_rtl(out):
    d = {"reg": [0] * 8, "ram": [0] * 256}
    for line in out.splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "CYC":
            d["cyc"], d["halted"] = int(p[1]), int(p[2])
        elif p[0] == "REG":
            d["reg"][int(p[1])] = int(p[2], 16)
        elif p[0] == "RAM":
            d["ram"][int(p[1])] = int(p[2], 16)
        elif p[0] == "LED":
            d["led"] = int(p[1], 16)
        elif p[0] == "VRAM":
            d["vram"] = int(p[1], 16)
    return d


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 2026
    os.makedirs(os.path.join(ROOT, "sim/out"), exist_ok=True)
    vvp = os.path.join(ROOT, "sim/out/tb_diff.vvp")
    subprocess.check_call(["iverilog", "-g2005", "-o", vvp] +
                          [os.path.join(ROOT, "rtl", f) for f in sorted(os.listdir(os.path.join(ROOT, "rtl"))) if f.endswith(".v")] +
                          [os.path.join(ROOT, "tb/tb_diff.v")])
    rnd = random.Random(seed)
    bad = 0
    total_insn = 0
    with tempfile.TemporaryDirectory() as tmp:
        for t in range(n):
            src = rnd_prog(rnd)
            a = Assembler()
            a.parse(src)
            rom, ram, lr, lm = a.assemble()
            prefix = os.path.join(tmp, "p")
            write_outputs(prefix, rom, ram, lr, lm)
            m = Machine(rom)
            if not m.run(1_000_000):
                print("модель не остановилась, программа #%d" % t); bad += 1; continue
            total_insn += m.insns
            out = subprocess.run(["vvp", "-n", vvp, "+rom=" + prefix + ".bin", "+maxcyc=2000000"],
                                 capture_output=True, text=True, cwd=ROOT).stdout
            r = parse_rtl(out)
            problems = []
            if not r.get("halted"):
                problems.append("RTL не дошёл до HALT")
            if r.get("reg") != m.regs:
                problems.append("регистры: RTL %s  модель %s" % ([hex(x) for x in r["reg"]], [hex(x) for x in m.regs]))
            if r.get("ram") != m.ram:
                diff = [i for i in range(256) if r["ram"][i] != m.ram[i]]
                problems.append("RAM расходится в ячейках %s" % diff[:8])
            if r.get("led") != m.led:
                problems.append("LED: RTL %02x  модель %02x" % (r.get("led", -1), m.led))
            vm = sum(v << (8 * i) for i, v in enumerate(m.vram))
            if r.get("vram") != vm:
                problems.append("VRAM: RTL %016x  модель %016x" % (r.get("vram", -1), vm))
            if r.get("cyc") != m.cycles - 1:
                problems.append("такты: RTL %s  модель %d(-1)" % (r.get("cyc"), m.cycles))
            if problems:
                bad += 1
                print("ПРОГРАММА #%d: %s" % (t, "; ".join(problems)))
                open(os.path.join(ROOT, "sim/out/diff_fail_%d.asm" % t), "w").write(src)
    print("diff_test: %d программ, %d команд на модели, расхождений: %d" % (n, total_insn, bad))
    print("RESULT:", "PASS" if bad == 0 else "FAIL")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
