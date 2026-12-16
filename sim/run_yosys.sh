#!/usr/bin/env bash
# Статическая проверка RTL yosys'ом: иерархия, отсутствие защёлок (latch), неописанных сигналов,
# конфликтов драйверов и статистика ресурсов. Запуск из корня проекта: bash sim/run_yosys.sh
set -e
cd "$(dirname "$0")/.."
mkdir -p docs/evidence
OUT=docs/evidence/yosys_synth.log
yosys -l $OUT -p "
  read_verilog -sv rtl/alu.v rtl/register_file.v rtl/program_counter.v rtl/lfsr16.v rtl/control_unit.v rtl/cpu_core.v rtl/mmio.v rtl/memory_top.v rtl/soc_top.v
  hierarchy -check -top SoC_Top
  proc
  check -assert
  tee -o docs/evidence/yosys_latch_count.txt select -count t:\$dlatch t:\$dlatchsr t:\$adlatch
  opt_clean
  tee -o docs/evidence/yosys_stat_generic.txt stat -width
" > /dev/null
grep -E "Found and reported|ERROR|Warning" $OUT || true
echo "---- число защёлок (должно быть 0):"
cat docs/evidence/yosys_latch_count.txt
