#!/usr/bin/env bash
# Временные диаграммы для отчёта (замена GTKWave): docs/evidence/*.png. Из корня проекта.
set -e
mkdir -p sim/out docs/evidence
# 1) НОД
bash sim/run_gcd.sh >/dev/null
python3 tools/plot_vcd.py sim/out/gcd.vcd docs/evidence/gcd_waveform.png
# 2) стиральная машина
iverilog -g2012 -o sim/out/tb_washing.vvp tb/tb_washing.v rtl/*.v
vvp sim/out/tb_washing.vvp >/dev/null
python3 tools/plot_wave.py sim/out/washing.vcd docs/evidence/washing_wave.png --unit ticks --width 9 \
  --sig tb_washing.keys:KEYS:bin --sig tb_washing.led:LED:hex --sig tb_washing.tick:TICK:line \
  --title "Стиральная машина: START, четыре этапа (налив 3 с, стирка 6 с, слив 3 с, отжим 4 с), «готово»"
# 3) змейка: один ход (клавиша D), записи в VRAM
iverilog -g2012 -o sim/out/tb_snake_test.vvp tb/tb_snake_test.v rtl/*.v
printf "08\n08\n00\n00\n00\n" > sim/out/keys_demo.hex
SG=$(python3 - <<'PY'
import sys; sys.path.insert(0, "tools")
from assembler import assemble_file
a, _, _ = assemble_file("asm/snake.asm"); print(a.syms["stepgo"], a.syms["gameover"])
PY
)
set -- $SG
vvp sim/out/tb_snake_test.vvp +rom=asm/snake.bin +ram=asm/snake.data.bin +keyfile=sim/out/keys_demo.hex \
    +nkeys=5 +stepgo=$1 +gameover=$2 +vcd=sim/out/snake.vcd >/dev/null
python3 tools/plot_wave.py sim/out/snake.vcd docs/evidence/snake_step_wave.png --t0 3900 --t1 4060 --width 9 \
  --sig tb_snake_test.keys:KEYS:bin --sig tb_snake_test.dut.mem_we:mem_we:bit \
  --sig tb_snake_test.wr_addr:"адрес записи":hex --sig tb_snake_test.wr_data:"данные записи":hex \
  --sig tb_snake_test.vram:VRAM:hex \
  --title "Змейка, один ход вправо: две записи в VRAM[4] (0x800C): гашение хвоста, затем зажигание головы"
