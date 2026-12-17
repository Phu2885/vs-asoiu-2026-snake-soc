; =============================================================================
; snake.asm — игра «Змейка» (вариант №2, оценка 5) на собственном ассемблере.
;
; Поле — LED-матрица 8x8 (VRAM, MMIO 0x8008..0x800F). Позиция клетки p = y*8 + x (0..63),
; строка 0 — верхняя, столбец 0 — левый. Змейка хранится в кольцевом буфере BUF[64] в RAM:
; TI — индекс хвоста, HI — индекс следующей записи головы (оба по модулю 64).
; Яблоко ставится кастомной командой RAND (аппаратный LFSR16): берутся младшие 6 бит,
; занятая клетка отбрасывается. Занятость клетки читается обратно из VRAM.
;
; Управление (KEYS): W = вверх, A = влево, S = вниз, D = вправо. Разворот на 180° игнорируется.
; Конец игры: удар о стену или о собственное тело — экран мигает, затем «X»;
; любая клавиша начинает новую игру. LED (8 бит) показывает счёт: длина - 3.
; Игровой цикл:  Loop: Input (клавиши) -> Logic (ход, яблоко, столкновения) -> Render (VRAM).
;
; Регистры:  r7 = 0x8000 (база MMIO, не меняется);  r4 = новая позиция головы,
;            r5 = текущая голова / кандидат яблока,  r6 = хвост;  r1,r2,r3 — временные.
; Макросы SETPIX/CLRPIX/TESTPIX портят r1,r2,r3 и принимают позицию в регистре.
; =============================================================================
        .equ KEYS,  0               ; смещения MMIO от базы 0x8000
        .equ TICK,  1
        .equ LED,   2
        .equ VRAM,  8
        .equ STEP,  30              ; тиков между ходами (100 тиков = 1 с): ход каждые 0,3 с
        .equ FLASH, 20              ; длительность вспышки при конце игры, тики

        .data
V_HEAD:  .word 0                    ; позиция головы
V_HI:    .word 0                    ; индекс записи головы в BUF
V_TI:    .word 0                    ; индекс хвоста в BUF
V_LEN:   .word 0                    ; длина змейки
V_DIR:   .word 0                    ; направление: 0 вверх, 1 влево, 2 вниз, 3 вправо
V_NDIR:  .word 0                    ; запрошенное игроком направление
V_APPLE: .word 0                    ; позиция яблока
V_T0:    .word 0                    ; момент последнего хода (TICK)
MASK:    .word 1, 2, 4, 8, 16, 32, 64, 128         ; 1 << x
DELTA:   .word -8, -1, 8, 1                        ; смещение позиции по направлению
XPAT:    .word 0x81, 0x42, 0x24, 0x18, 0x18, 0x24, 0x42, 0x81   ; картинка «X»
BUF:     .space 64                  ; кольцевой буфер: позиции клеток змейки

; ---- работа с пикселем: позиция p в регистре (r4/r5/r6) -----------------------
        .macro PIXADDR p            ; r1 = адрес строки в VRAM-окне, r3 = маска столбца
        SHR   r1, \p, 3             ; строка = p >> 3
        ADD   r1, r1, r7
        LDI   r2, 7
        AND   r2, r2, \p            ; столбец = p & 7
        LDI   r3, MASK
        ADD   r3, r3, r2
        LOAD  r3, [r3 + 0]          ; r3 = 1 << столбец
        .endm

        .macro SETPIX p             ; зажечь клетку
        PIXADDR \p
        LOAD  r2, [r1 + VRAM]
        OR    r2, r2, r3
        STORE r2, [r1 + VRAM]
        .endm

        .macro CLRPIX p             ; погасить клетку
        PIXADDR \p
        LOAD  r2, [r1 + VRAM]
        NOT   r3, r3
        AND   r2, r2, r3
        STORE r2, [r1 + VRAM]
        .endm

        .macro TESTPIX p            ; r2 != 0, если клетка горит
        PIXADDR \p
        LOAD  r2, [r1 + VRAM]
        AND   r2, r2, r3
        .endm

        .macro PUSH                 ; записать новую голову r4 в буфер и на экран
        LOAD  r1, [r0 + V_HI]
        LDI   r2, BUF
        ADD   r2, r2, r1
        STORE r4, [r2 + 0]          ; BUF[HI] = np
        INC   r1
        LDI   r2, 63
        AND   r1, r1, r2
        STORE r1, [r0 + V_HI]       ; HI = (HI + 1) & 63
        STORE r4, [r0 + V_HEAD]
        SETPIX r4
        .endm

        .macro PLACE_APPLE          ; новое яблоко в свободной клетке (RAND)
pa\@:   RAND  r5
        LDI   r1, 63
        AND   r5, r5, r1            ; кандидат: младшие 6 бит
        TESTPIX r5
        BNEZ  r2, pa\@              ; клетка занята — берём следующее число
        STORE r5, [r0 + V_APPLE]
        SETPIX r5
        .endm

        .macro FILL v               ; залить все строки экрана значением v
        LDI   r3, \v
        CLR   r1
        LDI   r2, 8
f\@:    ADD   r5, r7, r1
        STORE r3, [r5 + VRAM]
        INC   r1
        BNE   r1, r2, f\@
        .endm

        .macro DELAY n              ; пауза n тиков
        LOAD  r1, [r7 + TICK]
        LDI   r4, \n
d\@:    LOAD  r2, [r7 + TICK]
        SUB   r2, r2, r1
        BLTU  r2, r4, d\@
        .endm

; ============================== начало программы ==============================
        .text
        LI    r7, 0x8000
restart:
        FILL  0                     ; чистый экран
        LDI   r1, 3                 ; змейка длиной 3: клетки 33, 34, 35 (строка 4), голова справа
        STORE r1, [r0 + V_HI]
        STORE r1, [r0 + V_LEN]
        STORE r1, [r0 + V_DIR]
        STORE r1, [r0 + V_NDIR]
        STORE r0, [r0 + V_TI]
        STORE r0, [r7 + LED]        ; счёт 0
        LDI   r4, 33
        STORE r4, [r0 + BUF]
        SETPIX r4
        LDI   r4, 34
        STORE r4, [r0 + BUF + 1]
        SETPIX r4
        LDI   r4, 35
        STORE r4, [r0 + BUF + 2]
        STORE r4, [r0 + V_HEAD]
        SETPIX r4
        PLACE_APPLE
        LOAD  r1, [r7 + TICK]
        STORE r1, [r0 + V_T0]

; ------------------------------- игровой цикл -------------------------------
loop:                               ; ---- Input: опрос клавиш, пока не пришло время хода ----
        LOAD  r1, [r7 + KEYS]
        LDI   r2, 15
        AND   r1, r1, r2
        BEQZ  r1, nokey
        LDI   r2, 1
        AND   r3, r1, r2
        BEQZ  r3, k1
        STORE r0, [r0 + V_NDIR]     ; W: вверх (0)
        JUMP  nokey
k1:     LDI   r2, 2
        AND   r3, r1, r2
        BEQZ  r3, k2
        LDI   r4, 1                 ; A: влево
        STORE r4, [r0 + V_NDIR]
        JUMP  nokey
k2:     LDI   r2, 4
        AND   r3, r1, r2
        BEQZ  r3, k3
        LDI   r4, 2                 ; S: вниз
        STORE r4, [r0 + V_NDIR]
        JUMP  nokey
k3:     LDI   r4, 3                 ; D: вправо
        STORE r4, [r0 + V_NDIR]
nokey:  LOAD  r2, [r7 + TICK]
        LOAD  r3, [r0 + V_T0]
        SUB   r2, r2, r3            ; прошло тиков с прошлого хода
        LDI   r4, STEP
        BLTUL r2, r4, loop          ; рано — продолжаем опрос
stepgo: ADD   r3, r3, r4            ; (метка stepgo нужна тестам: здесь начинается обработка хода)
        STORE r3, [r0 + V_T0]       ; следующий ход через STEP тиков

                                    ; ---- Logic: направление и новая позиция головы ----
        LOAD  r1, [r0 + V_NDIR]
        LOAD  r2, [r0 + V_DIR]
        LDI   r3, 2
        XOR   r3, r2, r3            ; противоположное направление
        BEQ   r1, r3, keep          ; разворот на 180° запрещён
        MOV   r2, r1
        STORE r2, [r0 + V_DIR]
keep:   LOAD  r5, [r0 + V_HEAD]     ; r5 = p
        LDI   r3, DELTA
        ADD   r3, r3, r2
        LOAD  r3, [r3 + 0]
        ADD   r4, r5, r3            ; r4 = np = p + DELTA[dir]
        BEQZ  r2, w_up              ; проверка выхода за границу поля
        LDI   r3, 1
        BEQ   r2, r3, w_left
        LDI   r3, 2
        BEQ   r2, r3, w_down
        LDI   r3, 7                 ; вправо: столбец 7 -> стена
        AND   r3, r3, r5
        LDI   r1, 7
        BEQL  r3, r1, gameover
        JUMP  w_ok
w_up:   LDI   r3, 8                 ; вверх: p < 8 -> стена
        BLTUL r5, r3, gameover
        JUMP  w_ok
w_left: LDI   r3, 7                 ; влево: столбец 0 -> стена
        AND   r3, r3, r5
        BEQL  r3, r0, gameover
        JUMP  w_ok
w_down: LDI   r3, 64                ; вниз: np >= 64 -> стена
        BGEU  r4, r3, gameover
w_ok:   LOAD  r3, [r0 + V_APPLE]
        BEQL  r4, r3, eat           ; новая клетка — яблоко?

                                    ; ---- обычный ход: хвост убирается, голова добавляется ----
        LOAD  r1, [r0 + V_TI]
        LDI   r2, BUF
        ADD   r2, r2, r1
        LOAD  r6, [r2 + 0]          ; r6 = позиция хвоста
        CLRPIX r6                   ; Render: гасим хвост
        LOAD  r1, [r0 + V_TI]
        INC   r1
        LDI   r2, 63
        AND   r1, r1, r2
        STORE r1, [r0 + V_TI]       ; TI = (TI + 1) & 63
        TESTPIX r4                  ; врезались в собственное тело?
        BNEL  r2, r0, gameover
        PUSH                        ; Render: зажигаем новую голову
        JUMP  loop

eat:    LOAD  r1, [r0 + V_LEN]      ; ---- съели яблоко: хвост остаётся, длина растёт ----
        INC   r1
        STORE r1, [r0 + V_LEN]
        ADDI  r2, r1, -3
        STORE r2, [r7 + LED]        ; счёт = длина - 3
        PUSH
        LOAD  r1, [r0 + V_LEN]      ; (PUSH портит r1 — читаем длину заново)
        LDI   r2, 64                ; поле заполнено целиком — победа (завершаем игру)
        BEQL  r1, r2, gameover
        PLACE_APPLE
        JUMP  loop

; ------------------------------- конец игры -------------------------------
gameover:
        LDI   r6, 6                 ; шесть миганий экрана
blink:  FILL  255
        DELAY FLASH
        FILL  0
        DELAY FLASH
        DEC   r6
        BNEL  r6, r0, blink
        CLR   r1                    ; на экране «X», пока не нажмут клавишу
xp:     LDI   r3, XPAT
        ADD   r3, r3, r1
        LOAD  r3, [r3 + 0]
        ADD   r5, r7, r1
        STORE r3, [r5 + VRAM]
        INC   r1
        LDI   r2, 8
        BNE   r1, r2, xp
wk:     LOAD  r1, [r7 + KEYS]       ; ждём нажатия любой клавиши
        BEQZ  r1, wk
wr:     LOAD  r1, [r7 + KEYS]       ; и её отпускания
        BNEZ  r1, wr
        JUMP  restart
