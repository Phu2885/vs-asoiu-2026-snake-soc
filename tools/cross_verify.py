#!/usr/bin/env python3
"""Cross-verification ассемблера: образ, который собрал tools/assembler.py из asm/gcd.asm,
сравнивается слово в слово с ручным машкодом asm/gcd_machine.bin (его кодировал человек
по ISA и независимо проверял tools/disasm.py). Запуск: python3 tools/cross_verify.py"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from assembler import assemble_file


def read_bin(path):
    words = []
    for line in open(path, encoding="utf-8"):
        line = re.sub(r"//.*", "", line).strip().replace("_", "")
        if line:
            assert re.fullmatch(r"[01]{16}", line), (path, line)
            words.append(int(line, 2))
    return words


root = os.path.join(os.path.dirname(__file__), "..")
asm, rom, ram = assemble_file(os.path.join(root, "asm/gcd.asm"))
ref_rom = read_bin(os.path.join(root, "asm/gcd_machine.bin"))
ref_ram = read_bin(os.path.join(root, "asm/gcd_data.bin"))
ok = True
for name, got, ref in (("ROM", rom, ref_rom), ("RAM", ram, ref_ram)):
    if got == ref:
        print("%s: %d слов, совпадает с эталоном" % (name, len(got)))
    else:
        ok = False
        print("%s: РАСХОЖДЕНИЕ" % name)
        for i in range(max(len(got), len(ref))):
            g = got[i] if i < len(got) else None
            r = ref[i] if i < len(ref) else None
            if g != r:
                print("  [%d] ассемблер=%s  эталон=%s" % (i, g if g is None else "%04X" % g, r if r is None else "%04X" % r))
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
