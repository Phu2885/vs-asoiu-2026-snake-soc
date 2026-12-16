// =============================================================================
// Memory_Top — память и периферия системы (шина данных + шина команд).
//
//   Instruction ROM : 4096 x 16, чтение асинхронное по rom_addr.
//                     Образ грузится $readmemb из ROM_FILE.
//   Data RAM        : 256 x 16, адреса 0x0000..0x00FF. Запись синхронная, чтение
//                     синхронное (данные на mem_rdata через 1 такт, как у Block RAM).
//                     Начальное содержимое — $readmemb из RAM_FILE (если задан).
//   MMIO            : 0x8000..0x800F — модуль MMIO_Periph (клавиши, таймер, LED, VRAM 8x8).
//   Остальное адресное пространство: запись игнорируется, чтение даёт 0.
//
// MMIO-декодер: ram_sel = (addr[15:8] == 0x00), mmio_sel = (addr[15:4] == 0x800).
// Чтение MMIO фиксируется в mem_rdata тем же регистром, что и RAM, поэтому LOAD
// из любой области занимает одинаковое число тактов.
// =============================================================================
`timescale 1ns/1ps

module Memory_Top #(
    parameter ROM_FILE = "asm/gcd_machine.bin",
    parameter RAM_FILE = "",
    parameter TICK_DIV = 256
) (
    input  wire        clk,
    input  wire        rst,

    input  wire [11:0] rom_addr,
    output wire [15:0] rom_data,

    input  wire [15:0] mem_addr,
    input  wire [15:0] mem_wdata,
    input  wire        mem_we,
    output reg  [15:0] mem_rdata,

    input  wire [4:0]  keys_in,
    output wire [7:0]  led_out,
    output wire [63:0] vram_out
);
    reg [15:0] rom [0:4095];
    reg [15:0] ram [0:255];

    integer k;
    initial begin
        for (k = 0; k < 4096; k = k + 1) rom[k] = 16'h0000;
        for (k = 0; k < 256;  k = k + 1) ram[k] = 16'h0000;
        $readmemb(ROM_FILE, rom);
        if (RAM_FILE != "") $readmemb(RAM_FILE, ram);
    end

    assign rom_data = rom[rom_addr];

    wire ram_sel  = (mem_addr[15:8] == 8'h00);
    wire mmio_sel = (mem_addr[15:4] == 12'h800);
    wire [15:0] mmio_rdata;

    MMIO_Periph #(.TICK_DIV(TICK_DIV)) u_mmio (
        .clk(clk), .rst(rst),
        .sel(mmio_sel), .idx(mem_addr[3:0]), .we(mem_we), .wdata(mem_wdata),
        .rdata(mmio_rdata),
        .keys_in(keys_in), .led_out(led_out), .vram_out(vram_out)
    );

    always @(posedge clk) begin
        if (mem_we && ram_sel)
            ram[mem_addr[7:0]] <= mem_wdata;
        mem_rdata <= ram_sel  ? ram[mem_addr[7:0]] :
                     mmio_sel ? mmio_rdata         : 16'h0000;
    end
endmodule
