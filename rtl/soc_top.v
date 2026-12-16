// =============================================================================
// SoC_Top — верхний уровень системы на кристалле: ядро CPU_Core + Memory_Top
// (ROM, RAM, MMIO-декодер и периферия). Внешние выводы:
//   clk, rst      — такт и синхронный сброс
//   keys_in[4:0]  — клавиатура (бит0 вверх, 1 влево, 2 вниз, 3 вправо, 4 старт)
//   led_out[7:0]  — светодиоды
//   vram_out[63:0]— кадр LED-матрицы 8x8 (строка r = vram_out[8*r +: 8])
// =============================================================================
`timescale 1ns/1ps

module SoC_Top #(
    parameter ROM_FILE = "asm/gcd_machine.bin",
    parameter RAM_FILE = "",
    parameter TICK_DIV = 256
) (
    input  wire        clk,
    input  wire        rst,
    input  wire [4:0]  keys_in,
    output wire [7:0]  led_out,
    output wire [63:0] vram_out
);
    wire [11:0] rom_addr;
    wire [15:0] rom_data;
    wire [15:0] mem_addr, mem_wdata, mem_rdata;
    wire        mem_we;

    CPU_Core core (
        .clk(clk), .rst(rst),
        .rom_addr(rom_addr), .rom_data(rom_data),
        .mem_addr(mem_addr), .mem_wdata(mem_wdata), .mem_we(mem_we),
        .mem_rdata(mem_rdata)
    );

    Memory_Top #(.ROM_FILE(ROM_FILE), .RAM_FILE(RAM_FILE), .TICK_DIV(TICK_DIV)) mem (
        .clk(clk), .rst(rst),
        .rom_addr(rom_addr), .rom_data(rom_data),
        .mem_addr(mem_addr), .mem_wdata(mem_wdata), .mem_we(mem_we),
        .mem_rdata(mem_rdata),
        .keys_in(keys_in), .led_out(led_out), .vram_out(vram_out)
    );
endmodule
