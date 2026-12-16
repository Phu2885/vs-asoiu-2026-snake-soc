#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_scheme.py — из одного описания рисует структурную схему SoC и в draw.io (docs/architecture_soc.drawio),
и в PNG (docs/evidence/architecture_soc.png, для отчёта). Запуск из корня проекта: python3 tools/gen_scheme.py
"""
import html, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
W, H = 1560, 880

# id: (x, y, w, h, текст (первая строка — заголовок), стиль)   стили: ext, top, cont, blk, mem, io
BOX = {
 "soc":   (20, 70, 1290, 790, "SoC_Top   (clk, rst, keys_in[4:0] → led_out[7:0], vram_out[63:0])", "top"),
 "rom":   (50, 120, 320, 130, "Instruction ROM 4096 × 16\n(Memory_Top.rom, чтение асинхронное)\nпрограмма: .bin от ассемблера", "mem"),
 "core":  (50, 330, 690, 500, "CPU_Core — 16-битное ядро, гарвардская архитектура", "cont"),
 "pc":    (80, 390, 170, 90, "Program_Counter\npc[11:0]\n+1 / JUMP / BRANCH", "blk"),
 "ir":    (300, 390, 170, 90, "IR (16 бит)\nинструкция из ROM", "blk"),
 "cu":    (80, 520, 390, 130, "Control_Unit\nFSM: FETCH → EXEC → LOAD\nдекодер op = ir[15:12]\nуправляющие сигналы", "blk"),
 "rf":    (510, 390, 200, 110, "Register_File\n8 × 16 бит, R0 ≡ 0\n2 чтения + 1 запись", "blk"),
 "alu":   (510, 530, 200, 120, "ALU\nADD SUB AND OR\nXOR NOT SHL SHR\nфлаги eq, ltu", "blk"),
 "lfsr":  (80, 690, 200, 110, "LFSR16\nRAND (op 0xF)\nx¹⁶+x¹⁴+x¹³+x¹¹+1\nseed 0xACE1", "blk"),
 "wb":    (320, 690, 390, 110, "Write-back MUX\nALU | данные из памяти | imm9 | LFSR\n→ запись в Register_File", "blk"),
 "mem":   (790, 120, 480, 710, "Memory_Top — шина данных и декодер адреса", "cont"),
 "ram":   (810, 170, 200, 120, "Data RAM 256 × 16\nадреса 0x0000..0x00FF\nчтение синхронное", "mem"),
 "dec":   (1040, 170, 210, 120, "Декодер адреса\nA[15:8]=0x00 → RAM\nA[15:4]=0x800 → MMIO\nиначе чтение даёт 0", "blk"),
 "mmio":  (810, 330, 440, 480, "MMIO_Periph — периферия (memory-mapped I/O)", "cont"),
 "keys":  (830, 380, 400, 70, "KEYS  0x8000  чтение\nb0 W · b1 A · b2 S · b3 D · b4 START", "io"),
 "tick":  (830, 465, 400, 70, "TICK  0x8001  чтение\n16-битный счётчик, +1 каждые 256 тактов", "io"),
 "led":   (830, 550, 400, 70, "LED  0x8002  чтение/запись\n8 светодиодов (стиралка: этапы; змейка: счёт)", "io"),
 "vram":  (830, 635, 400, 150, "VRAM  0x8008 … 0x800F  чтение/запись\n8 строк матрицы 8 × 8, бит x = столбец x\nстрока 0 — верхняя\nзмейка рисует сюда, мост читает vram_out", "io"),
 "play":  (1340, 140, 200, 110, "play.py\nтерминал ANSI\nклавиши W A S D, ␣, q", "ext"),
 "tb":    (1340, 330, 200, 450, "tb_play.v (мост)\n\n$fgetc(stdin) → keys_in\nкадр = 1280 тактов clk\n= 5 тиков (1/20 с)\n\nв конце кадра печатает\n«F vram led tick»\n\nВнешний мир SoC:\nкнопки и экран", "ext"),
}
STYLE = {
 "ext":  ("#fff4e0", "#e65100", 1.8, False),
 "top":  ("#fafafa", "#37474f", 2.2, False),
 "cont": ("#eef5fb", "#1f4e79", 1.8, False),
 "blk":  ("#e3f1e3", "#2e7d32", 1.5, False),
 "mem":  ("#f3e5f5", "#6a1b9a", 1.5, False),
 "io":   ("#fff9c4", "#9a7d0a", 1.5, False),
}
# рёбра: (подпись, цвет, [точки ломаной (x, y)], (положение подписи x, y))
EDGES = [
 ("stdin ↓ w a s d ␣ / '.'      stdout ↑ кадр", "#e65100", [(1440, 250), (1440, 330)], (1450, 282)),
 ("keys_in[4:0]", "#e65100", [(1340, 415), (1230, 415)], (1240, 405)),
 ("led_out[7:0]", "#9a7d0a", [(1230, 585), (1340, 585)], (1240, 575)),
 ("vram_out[63:0]", "#9a7d0a", [(1230, 710), (1340, 710)], (1236, 700)),
 ("pc[11:0]", "#1f4e79", [(150, 390), (150, 250)], (156, 290)),
 ("ir[15:0]", "#1f4e79", [(340, 250), (340, 390)], (346, 290)),
 ("op, rd, rs, imm", "#2e7d32", [(385, 470), (385, 520)], (392, 492)),
 ("rs1, rs2", "#2e7d32", [(610, 500), (610, 530)], (618, 510)),
 ("результат ALU", "#2e7d32", [(610, 650), (610, 690)], (618, 668)),
 ("RAND", "#2e7d32", [(280, 745), (320, 745)], (282, 733)),
 ("mem_addr,\nmem_wdata,\nmem_we", "#6a1b9a", [(740, 440), (790, 440)], (680, 405)),
 ("mem_rdata", "#6a1b9a", [(790, 760), (740, 760)], (696, 744)),
]
OUTS = []


def drawio():
    cells = ['<mxCell id="0"/><mxCell id="1" parent="0"/>']
    title = ("<b style='font-size:16px'>Структурная схема SoC — 16-битное процессорное ядро + MMIO (оценка 5)</b><br>"
             "Курсовая ВС АСОИУ · До Тхе Фу · ИУ5И-51Б · №7 НОД → №23 Washing Machine → №2 Snake (LFSR, LED 8×8, WASD)")
    cells.append('<mxCell id="title" value="%s" style="text;html=1;whiteSpace=wrap;align=left;verticalAlign=top;fontSize=12;" '
                 'vertex="1" parent="1"><mxGeometry x="20" y="8" width="1200" height="50" as="geometry"/></mxCell>' % html.escape(title, quote=True))
    for bid, (x, y, w, h, text, st) in BOX.items():
        fill, line, lw, dashed = STYLE[st]
        head, _, rest = text.partition("\n")
        val = "<b>%s</b>" % html.escape(head) + ("<br>" + "<br>".join(html.escape(t) for t in rest.split("\n")) if rest else "")
        if st in ("top", "cont"):
            style = ("rounded=1;whiteSpace=wrap;html=1;arcSize=2;fillColor=%s;strokeColor=%s;strokeWidth=%s;fontSize=12;"
                     "verticalAlign=top;align=left;spacingLeft=10;spacingTop=4;" % (fill, line, lw))
            val = "<b>%s</b>" % html.escape(head)
        else:
            style = "rounded=1;whiteSpace=wrap;html=1;arcSize=8;fillColor=%s;strokeColor=%s;strokeWidth=%s;fontSize=11;" % (fill, line, lw)
        cells.append('<mxCell id="%s" value="%s" style="%s" vertex="1" parent="1"><mxGeometry x="%d" y="%d" width="%d" height="%d" as="geometry"/></mxCell>'
                     % (bid, html.escape(val, quote=True), style, x, y, w, h))
    for i, (lab, col, pts, (lx, ly)) in enumerate(EDGES):
        mid = "".join('<mxPoint x="%d" y="%d"/>' % p for p in pts[1:-1])
        cells.append('<mxCell id="e%d" value="" style="rounded=0;html=1;strokeColor=%s;strokeWidth=2;endArrow=block;endFill=1;" edge="1" parent="1">'
                     '<mxGeometry relative="1" as="geometry"><mxPoint x="%d" y="%d" as="sourcePoint"/><mxPoint x="%d" y="%d" as="targetPoint"/>%s</mxGeometry></mxCell>'
                     % (i, col, pts[0][0], pts[0][1], pts[-1][0], pts[-1][1], ("<Array as=\"points\">%s</Array>" % mid) if mid else ""))
        cells.append('<mxCell id="el%d" value="%s" style="text;html=1;align=left;verticalAlign=middle;fontSize=10;fontColor=%s;" vertex="1" parent="1">'
                     '<mxGeometry x="%d" y="%d" width="200" height="40" as="geometry"/></mxCell>' % (i, html.escape(html.escape(lab).replace(chr(10), '<br>'), quote=True), col, lx, ly - 8))
    for j, (lab, x, y) in enumerate(OUTS):
        cells.append('<mxCell id="o%d" value="%s" style="text;html=1;align=left;verticalAlign=middle;fontSize=11;fontColor=#9a7d0a;" vertex="1" parent="1">'
                     '<mxGeometry x="%d" y="%d" width="140" height="22" as="geometry"/></mxCell>' % (j, html.escape("→ " + lab), x - 40, y))
    xml = ('<mxfile host="app.diagrams.net"><diagram id="arch-soc" name="Архитектура SoC"><mxGraphModel dx="1600" dy="900" grid="1" '
           'gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="%d" pageHeight="%d" '
           'math="0" shadow="0"><root>%s</root></mxGraphModel></diagram></mxfile>' % (W, H, "".join(cells)))
    with open(os.path.join(ROOT, "docs", "architecture_soc.drawio"), "w", encoding="utf-8") as f:
        f.write(xml)


def png():
    fig, ax = plt.subplots(figsize=(W / 100, H / 100))
    ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
    ax.text(20, 14, "Структурная схема SoC — 16-битное процессорное ядро + MMIO (оценка 5)", fontsize=14, fontweight="bold", va="top")
    ax.text(20, 40, "Курсовая ВС АСОИУ · До Тхе Фу · ИУ5И-51Б · №7 НОД → №23 Washing Machine → №2 Snake (LFSR, LED 8×8, WASD)", fontsize=10, va="top")
    order = ["soc", "core", "mem", "mmio"]
    for bid in order + [b for b in BOX if b not in order]:
        x, y, w, h, text, st = BOX[bid]
        fill, line, lw, _ = STYLE[st]
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=8", fc=fill, ec=line, lw=lw))
        head, _, rest = text.partition("\n")
        if st in ("top", "cont"):
            ax.text(x + 10, y + 8, head, fontsize=10.2, fontweight="bold", va="top")
        else:
            ax.text(x + w / 2, y + 8, head, fontsize=10.2, fontweight="bold", ha="center", va="top")
            ax.text(x + w / 2, y + 28, rest, fontsize=9.0, ha="center", va="top", linespacing=1.35)
    for lab, col, pts, (lx, ly) in EDGES:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        ax.plot(xs[:-1], ys[:-1], color=col, lw=1.8)
        ax.annotate("", xy=pts[-1], xytext=pts[-2], arrowprops=dict(arrowstyle="-|>", color=col, lw=1.8))
        ax.text(lx, ly, lab, fontsize=8.6, color=col, ha="left", va="center")
    for lab, x, y in OUTS:
        ax.text(x - 50, y, "→ " + lab, fontsize=8.5, color="#9a7d0a", va="center")
    fig.savefig(os.path.join(ROOT, "docs", "evidence", "architecture_soc.png"), dpi=110, bbox_inches="tight")


if __name__ == "__main__":
    drawio(); png()
    print("записано: docs/architecture_soc.drawio, docs/evidence/architecture_soc.png")
