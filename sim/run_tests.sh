#!/usr/bin/env bash
# Полная регрессия проекта (то же, что `make test`). Запуск из корня проекта: bash sim/run_tests.sh
# Журнал: docs/evidence/regression.log. Нужны iverilog, vvp, yosys, python3.
cd "$(dirname "$0")/.."
PY=${PY:-python3}
mkdir -p docs/evidence sim/out
$PY tools/assembler.py asm/gcd.asm >/dev/null && $PY tools/assembler.py asm/washing.asm >/dev/null && $PY tools/assembler.py asm/snake.asm >/dev/null
{
echo "== $(date) =="
echo "-- ассемблер: юнит-тесты";                                   $PY tests/test_assembler.py 2>&1 | tail -3
echo "-- ассемблер: cross-verification с ручным машинным кодом";   $PY tools/cross_verify.py
echo "-- RTL: НОД (машинный код), 419 прогонов";                   bash sim/run_gcd.sh 2>&1 | tail -3
echo "-- RTL: LFSR16 (RAND)"
iverilog -g2012 -o sim/out/tb_lfsr.vvp tb/tb_lfsr.v rtl/lfsr16.v && vvp sim/out/tb_lfsr.vvp | grep -v finish
echo "-- RTL: стиральная машина"
iverilog -g2012 -o sim/out/tb_washing.vvp tb/tb_washing.v rtl/*.v && vvp sim/out/tb_washing.vvp | grep -v "finish\|readmem"
echo "-- дифференциальный тест RTL против модели ISA (400 случайных программ)"; $PY tools/diff_test.py 400 2026 | tail -2
echo "-- Змейка на модели ISA против эталонной модели игры";       $PY tests/test_snake.py 300 | tail -2
echo "-- Змейка на RTL против эталонной модели игры";              $PY tests/test_snake_rtl.py 12 | tail -3
echo "-- интерактивный мост (play.py + tb_play.v), 6 партий";      $PY tests/test_bridge.py 6 | tail -3
echo "-- графический мост (окно pygame, без экрана), клавиши терминала"
if $PY -c "import pygame" 2>/dev/null; then $PY tests/test_gui.py 2>&1 | tail -4; else $PY -c "import sys; sys.path.insert(0,'tools'); import play; assert play.parse_keys('цфыв'.encode())==['w','a','s','d']; print('pygame не установлен: проверка окна пропущена (pip3 install pygame); клавиши терминала: ok')"; fi
echo "-- yosys: иерархия, check, защёлки";                         bash sim/run_yosys.sh 2>&1 | tail -2
} 2>&1 | tee docs/evidence/regression.log
