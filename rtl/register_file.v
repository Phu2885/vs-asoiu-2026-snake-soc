// =============================================================================
// Register_File — 8 регистров по 16 бит, два асинхронных порта чтения,
// один синхронный порт записи.
//
//  * R0 — константа 0: чтение всегда даёт 0, запись в R0 игнорируется.
//  * Сброс — синхронный, активный уровень 1: все регистры -> 0.
// =============================================================================
`timescale 1ns/1ps

module Register_File (
    input  wire        clk,
    input  wire        rst,
    input  wire        we,
    input  wire [2:0]  waddr,
    input  wire [15:0] wdata,
    input  wire [2:0]  raddr_a,
    input  wire [2:0]  raddr_b,
    output wire [15:0] rdata_a,
    output wire [15:0] rdata_b
);
    reg [15:0] regs [0:7];
    integer i;

    always @(posedge clk) begin
        if (rst) begin
            for (i = 0; i < 8; i = i + 1)
                regs[i] <= 16'h0000;
        end else if (we && (waddr != 3'd0)) begin
            regs[waddr] <= wdata;
        end
    end

    assign rdata_a = (raddr_a == 3'd0) ? 16'h0000 : regs[raddr_a];
    assign rdata_b = (raddr_b == 3'd0) ? 16'h0000 : regs[raddr_b];
endmodule
