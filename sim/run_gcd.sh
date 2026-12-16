#!/usr/bin/env bash
# Сборка и запуск регрессии НОД. Запускать из корня проекта:  bash sim/run_gcd.sh
set -e
mkdir -p sim/out
iverilog -g2005 -Wall -o sim/out/tb_gcd.vvp rtl/*.v tb/tb_gcd.v
vvp -n sim/out/tb_gcd.vvp | tee sim/out/gcd_sim.log
# временные диаграммы демо-прогона: gtkwave sim/out/gcd.vcd
