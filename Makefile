# Курсовая ВС АСОИУ: SoC на Verilog + ассемблер + игра «Змейка».
# Нужны: iverilog (+vvp), yosys, python3, matplotlib (только для диаграмм).
.PHONY: all asm test quick play play-gui play-washing yosys waves schemes clean

PY ?= python3

all: asm

asm:                       ## собрать все программы ассемблером
	$(PY) tools/assembler.py asm/gcd.asm
	$(PY) tools/assembler.py asm/washing.asm
	$(PY) tools/assembler.py asm/snake.asm

quick: asm                 ## быстрая проверка (~1 мин): ассемблер, ISS, змейка на модели
	$(PY) tests/test_assembler.py
	$(PY) tools/cross_verify.py
	$(PY) tests/test_snake.py 60

test: asm                  ## полная регрессия, журнал в docs/evidence/regression.log
	bash sim/run_tests.sh

play:                      ## играть в «Змейку» руками (W A S D / стрелки, q — выход)
	$(PY) tools/play.py snake

play-gui:                  ## то же в окне pygame (pip3 install pygame)
	$(PY) tools/play.py --gui

play-washing:              ## стиральная машина: пробел = Старт/Отмена
	$(PY) tools/play.py washing

yosys:
	bash sim/run_yosys.sh

waves:                     ## диаграммы из VCD в docs/evidence (нужен matplotlib)
	bash sim/run_waves.sh

schemes:                   ## схема архитектуры: draw.io + PNG
	$(PY) tools/gen_scheme.py

clean:
	rm -rf sim/out
