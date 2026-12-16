// =============================================================================
// MMIO_Periph — периферия SoC, подключённая к шине данных (memory-mapped I/O).
//
// Область MMIO: 0x8000..0x800F (mem_addr[15:4] == 0x800). Все смещения < 32,
// поэтому программа держит базу 0x8000 в одном регистре и пользуется [rb + imm6].
//
//   смещ.  регистр   доступ  назначение
//   0x0    KEYS      R       клавиатура: бит0 вверх (W), бит1 влево (A), бит2 вниз (S),
//                            бит3 вправо (D), бит4 «старт/действие»; значение даёт внешний мир
//                            (тестбенч или интерактивный мост)
//   0x1    TICK      R       свободный 16-битный счётчик; +1 каждые TICK_DIV тактов clk
//   0x2    LED       R/W     8 светодиодов (младшие 8 бит)
//   0x8-F  VRAM      R/W     8 строк матрицы 8x8, младшие 8 бит; бит x = столбец x, строка 0 — верхняя
//   остальные        —       чтение даёт 0, запись игнорируется
//
// Чтение асинхронное (комбинационное); синхронность по времени, как у RAM, обеспечивает
// Memory_Top (регистр mem_rdata). Запись синхронная, сброс синхронный.
// =============================================================================
`timescale 1ns/1ps

module MMIO_Periph #(
    parameter TICK_DIV = 256
) (
    input  wire        clk,
    input  wire        rst,

    input  wire        sel,          // адрес попал в область MMIO
    input  wire [3:0]  idx,          // смещение регистра
    input  wire        we,           // запись (уже с учётом sel)
    input  wire [15:0] wdata,
    output reg  [15:0] rdata,

    input  wire [4:0]  keys_in,      // внешний вход: состояние клавиш
    output wire [7:0]  led_out,      // выход на светодиоды
    output wire [63:0] vram_out      // кадр матрицы 8x8: строка r = vram_out[8*r +: 8]
);
    reg [7:0]  led;
    reg [63:0] vram;
    reg [15:0] tick;
    integer    pre;

    always @(posedge clk) begin
        if (rst) begin
            led  <= 8'h00;
            vram <= 64'd0;
            tick <= 16'd0;
            pre  <= 0;
        end else begin
            if (pre == TICK_DIV - 1) begin
                pre  <= 0;
                tick <= tick + 16'd1;
            end else begin
                pre <= pre + 1;
            end
            if (we && sel) begin
                if (idx == 4'd2)  led <= wdata[7:0];
                if (idx[3])       vram[{idx[2:0], 3'b000} +: 8] <= wdata[7:0];
            end
        end
    end

    always @* begin
        rdata = 16'h0000;
        if (sel) begin
            if (idx == 4'd0)      rdata = {11'd0, keys_in};
            else if (idx == 4'd1) rdata = tick;
            else if (idx == 4'd2) rdata = {8'd0, led};
            else if (idx[3])      rdata = {8'd0, vram[{idx[2:0], 3'b000} +: 8]};
        end
    end

    assign led_out  = led;
    assign vram_out = vram;
endmodule
