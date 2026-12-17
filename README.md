# Курсовая по ВС АСОИУ: процессорное ядро и SoC с игрой «Змейка»

До Тхе Фу, группа ИУ5И-51Б, №25 в журнале. Целевая оценка — 5.

Задание: https://github.com/koctamasl/VS_ASOIU_2026 (папка «Курсовая работа»).
Мой репозиторий: https://github.com/Phu2885/vs-asoiu-2026-snake-soc

Вариант получен скриптом `variant/variant_check.py`:

| Оценка | Задание |
|---|---|
| 3 | №7 НОД (алгоритм Евклида), программа в машинных кодах, данные и ответ в RAM |
| 4 | №23 Washing Machine: свой ассемблер, MMIO (кнопка, светодиоды), этапы стирки на LED |
| 5 | №2 Snake: матрица LED 8×8, управление WASD, тело змейки в кольцевом буфере в RAM, кастомная команда `RAND` (LFSR) для яблок, играть нужно руками |

Всё построено на одном 16-битном процессоре на Verilog. Программы пишутся на собственном ассемблере (`tools/assembler.py`), для игры сделан мост между клавиатурой и симулятором, в виде терминала и в виде окна.

## Что нужно

macOS: `brew install icarus-verilog yosys`, Python 3. Для игры в окне ещё `pip3 install pygame`, а `matplotlib` нужен только для диаграмм.

## Как запустить

```bash
bash sim/run_tests.sh                      # все тесты, около полутора минут, журнал в docs/evidence/regression.log
python3 tools/play.py                      # играть в «Змейку» в терминале: W A S D или стрелки, q — выход
python3 tools/play.py --gui                # то же в окне pygame
python3 tools/play.py washing              # стиральная машина: пробел = Старт/Отмена (тоже есть --gui)
python3 tools/assembler.py asm/snake.asm   # собрать программу: asm/snake.bin, .hex, .lst
```

Те же команды есть в `Makefile`: `make test`, `make play`, `make play-gui`, `make play-washing`, `make quick`, `make waves`, `make schemes`.

По оценкам:

| Оценка | Где в коде | Запуск | Что смотреть |
|---|---|---|---|
| 3 | `asm/gcd_machine.bin` (13 слов), `asm/gcd_data.bin`, `tb/tb_gcd.v` | `bash sim/run_gcd.sh` | `PASS 419/419`, диаграмма `docs/evidence/gcd_waveform.png` |
| 4 | `asm/washing.asm`, `tools/assembler.py`, `tb/tb_washing.v` | `python3 tools/play.py washing`; автотест: `mkdir -p sim/out && iverilog -g2012 -o sim/out/tb_washing.vvp tb/tb_washing.v rtl/*.v && vvp sim/out/tb_washing.vvp` | светодиоды: налив, стирка, слив, отжим, «готово»; `docs/evidence/washing_wave.png`; `python3 tools/cross_verify.py` |
| 5 | `asm/snake.asm`, `rtl/lfsr16.v`, `rtl/mmio.v`, `tools/play.py`, `tools/play_gui.py`, `tb/tb_play.v` | `python3 tools/play.py --gui` | сама игра, `docs/evidence/snake_step_wave.png`, схема `docs/architecture_soc.drawio` |

## Структура

| Путь | Что там |
|---|---|
| `rtl/` | Verilog: `alu.v`, `register_file.v`, `program_counter.v`, `lfsr16.v`, `control_unit.v`, `cpu_core.v`, `mmio.v`, `memory_top.v`, `soc_top.v` |
| `asm/` | `gcd.asm`, `washing.asm`, `snake.asm` и результат ассемблера (`.bin` для `$readmemb`, `.hex`, `.lst`); `gcd_machine.bin` — НОД, набранный вручную |
| `tools/` | `assembler.py`, `isa_sim.py` (модель системы команд), `play.py` и `play_gui.py` (мост), `cross_verify.py`, `diff_test.py`, `disasm.py`, `plot_wave.py`, `plot_vcd.py`, `gen_scheme.py`, `make_screens.py` |
| `tb/` | тестбенчи: `tb_gcd.v`, `tb_washing.v`, `tb_lfsr.v`, `tb_diff.v`, `tb_snake_test.v`, `tb_play.v` |
| `tests/` | `test_assembler.py`, `test_snake.py`, `test_snake_rtl.py`, `test_bridge.py`, `test_gui.py`, `snake_ref.py` (модель игры для проверки) |
| `sim/` | скрипты запуска (`run_tests.sh`, `run_gcd.sh`, `run_yosys.sh`, `run_waves.sh`); временные файлы в `sim/out/` |
| `docs/` | схема `architecture_soc.drawio`, `evidence/` (диаграммы, журналы), `requirements/` (ТЗ) |
| `report/` | расчётно-пояснительная записка (`.docx`) |
| `variant/` | скрипт варианта |

## Процессор

* Слово 16 бит, 8 регистров r0..r7 (`r0` всегда 0), счётчик команд 12 бит.
* Гарвардская архитектура: Instruction ROM 4096×16 и Data RAM 256×16.
* Команда выполняется за два такта (FETCH → EXEC), `LOAD` за три.
* Кастомная команда `RAND rd` — аппаратный LFSR на 16 бит (полином x¹⁶+x¹⁴+x¹³+x¹¹+1, начальное значение 0xACE1, период 65535). Это `RAND_GEN` из задания.

Схема: `docs/architecture_soc.drawio` (PNG: `docs/evidence/architecture_soc.png`).

### Система команд

Код операции `op = ir[15:12]`. Форматы:

* R: `op | rd[11:9] | rs1[8:6] | rs2[5:3] | 000`
* I: `op | rd[11:9] | rs1[8:6] | imm6[5:0]` (imm6 со знаком); `LDI`: `op | rd[11:9] | imm9[8:0]`
* B: `op | rs1[11:9] | rs2[8:6] | off6[5:0]` (смещение от pc+1, ±32 слова)
* J: `op | addr12`

| Код | Команда | Что делает |
|---|---|---|
| 0x0 | `ADD rd, rs1, rs2` | rd = rs1 + rs2 |
| 0x1 | `SUB rd, rs1, rs2` | rd = rs1 − rs2 |
| 0x2 | `AND rd, rs1, rs2` | rd = rs1 & rs2 |
| 0x3 | `OR rd, rs1, rs2` | rd = rs1 \| rs2 |
| 0x4 | `XOR rd, rs1, rs2` | rd = rs1 ^ rs2 |
| 0x5 | `NOT rd, rs1` | rd = ~rs1 |
| 0x6 | `ADDI rd, rs1, imm6` | rd = rs1 + imm6 |
| 0x7 | `LDI rd, imm9` | rd = imm9 (0..511) |
| 0x8 | `LOAD rd, [rs1 + imm6]` | rd = MEM[rs1 + imm6] (RAM или MMIO) |
| 0x9 | `STORE rd, [rs1 + imm6]` | MEM[rs1 + imm6] = rd |
| 0xA | `JUMP addr12` | pc = addr12 |
| 0xB | `BEQ rs1, rs2, метка` | если rs1 == rs2, переход |
| 0xC | `BNE rs1, rs2, метка` | если rs1 != rs2, переход |
| 0xD | `BLTU rs1, rs2, метка` | если rs1 < rs2 (без знака), переход |
| 0xE | `SHL/SHR rd, rs1, n` | сдвиг на n = 0..15 (бит 5 поля imm: 1 = вправо) |
| 0xF | `RAND rd` | rd = очередное значение LFSR16 |

`HALT` — это `JUMP` на себя. Подпрограмм (`CALL/RET`) нет, повторяющиеся куски оформлены макросами. Псевдокоманды ассемблера: `NOP MOV CLR INC DEC LI HALT BEQZ BNEZ BGTU BGEU BLEU`, а для переходов дальше ±32 слов `BEQL BNEL BLTUL`.

### Карта адресов

| Адрес | Устройство | Доступ |
|---|---|---|
| `0x0000..0x00FF` | Data RAM 256×16 | чтение/запись |
| `0x8000` | KEYS: b0 W, b1 A, b2 S, b3 D, b4 START | чтение |
| `0x8001` | TICK: счётчик, +1 каждые 256 тактов | чтение |
| `0x8002` | LED: 8 светодиодов | чтение/запись |
| `0x8008..0x800F` | VRAM: 8 строк матрицы 8×8, бит x = столбец x, строка 0 сверху | чтение/запись |

Время считается так: 1 тик = 256 тактов, 100 тиков = 1 секунда. Стирка: налив 3 с, стирка 6 с, слив 3 с, отжим 4 с. Змейка делает ход каждые 30 тиков (0,3 с). База MMIO `0x8000` лежит в регистре `r7`, обращения идут через `[r7 + imm6]`.

## Ассемблер

`tools/assembler.py` работает в два прохода. Поддерживает метки, комментарии (`;`, `//`, `#`), секции `.text` и `.data`, `.equ`, `.word`, `.space`, выражения, макросы `.macro … .endm` с параметрами и уникальными метками, псевдокоманды, сообщения об ошибках с номером строки. На выходе `.bin` (для `$readmemb`, с мнемониками в комментариях), `.hex`, `.lst` и образ RAM `.data.bin`.

Проверка: `python3 tools/cross_verify.py` сравнивает вывод ассемблера для `asm/gcd.asm` с НОД, набранным вручную в `asm/gcd_machine.bin`. Они совпадают побитно.

## Змейка и мост

Игровой цикл `asm/snake.asm`: **Input** (опрос KEYS) → **Logic** (ход каждые 30 тиков, проверка стен, тела и яблока) → **Render** (запись в VRAM). Тело змейки лежит в кольцевом буфере на 64 позиции в RAM, индексы головы и хвоста считаются по модулю 64. Яблоко ставится командой `RAND` (младшие 6 бит), если клетка занята, бросок повторяется. Когда змейка съедает яблоко, хвост не убирается и она растёт. Игра кончается при ударе о стену или о себя, а также при победе (длина 64): 6 миганий, затем «X», любая клавиша начинает заново. Светодиоды показывают счёт (длина минус 3).

Мост (`tools/play.py` и `tb/tb_play.v`): `play.py` запускает симулятор `vvp` и каждые 1/20 с отправляет ему один символ (нажатая клавиша или `.`). Тестбенч подаёт её на вход `KEYS`, гоняет процессор 1280 тактов (5 тиков) и отвечает строкой `F <VRAM> <LED> <TICK>`. Python только рисует кадр и ничего не знает о правилах игры, а играет настоящий RTL. Режим без терминала для проверок: `python3 tools/play.py snake --fps 0 --keys "dddw..."`.

Окно (`tools/play_gui.py`, ключ `--gui`) использует тот же обмен с симулятором. В нём клавиши можно держать, работает и русская раскладка (ц ф ы в). Яблоко рисуется красным (и в окне, и в терминале): тестбенч печатает в строке кадра ячейку RAM[6] с позицией яблока, так что оно не сливается со змейкой, даже когда голова рядом. Это просто подсказка при рисовании, ключ `--mono` в окне её отключает.

## Тесты

Всё запускается командой `bash sim/run_tests.sh`:

| Что проверяется | Как | Итог |
|---|---|---|
| НОД в машинных кодах | `tb/tb_gcd.v`, 419 пар чисел | PASS 419/419 |
| Ассемблер | 14 юнит-тестов и cross-verification | PASS |
| Все команды и MMIO | 400 случайных программ: RTL против модели `isa_sim.py` | 0 расхождений |
| LFSR16 | `tb/tb_lfsr.v`: период 65535, нулевого состояния нет | PASS |
| Стиральная машина | `tb/tb_washing.v`: этапы, отмена, повторный запуск | PASS |
| Змейка на модели | 312 сценариев и игра до победы против отдельной модели игры | 0 расхождений |
| Змейка на RTL | 25 сценариев, включая победу 64/64 | 0 расхождений |
| Мост | 6 партий подряд через `play.py` и `tb_play.v` | PASS |
| Окно | `tests/test_gui.py` без экрана: нажатия, «X», снимки | PASS |
| Защёлки и иерархия | `yosys`: `hierarchy -check`, `proc`, `check -assert` | 0 защёлок |

Диаграммы в `docs/evidence/` строятся скриптами `plot_wave.py` и `plot_vcd.py` из `.vcd` (пересборка: `bash sim/run_waves.sh`). Файлы `.vcd` создаются в `sim/out/` при запуске и открываются в GTKWave.
