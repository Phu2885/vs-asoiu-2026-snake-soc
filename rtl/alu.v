// =============================================================================
// ALU — арифметико-логическое устройство 16 бит (чисто комбинационное).
//
// Операции (код op):  0 ADD   1 SUB   2 AND   3 OR   4 XOR   5 NOT(a)
//                     6 SHL(a, b[3:0])   7 SHR(a, b[3:0]), сдвиги логические.
//
// Флагов-регистра в ISA нет: сравнение для ветвлений выдаётся комбинационно
//   eq  = (a == b)          — для BEQ / BNE
//   ltu = (a <  b), unsigned — для BLTU
// Эти два сигнала читает Control_Unit в фазе EXEC команды перехода.
// =============================================================================
`timescale 1ns/1ps

module ALU (
    input  wire [15:0] a,
    input  wire [15:0] b,
    input  wire [2:0]  op,
    output reg  [15:0] y,
    output wire        eq,
    output wire        ltu
);
    localparam [2:0] ALU_ADD = 3'd0,
                     ALU_SUB = 3'd1,
                     ALU_AND = 3'd2,
                     ALU_OR  = 3'd3,
                     ALU_XOR = 3'd4,
                     ALU_NOT = 3'd5,
                     ALU_SHL = 3'd6,
                     ALU_SHR = 3'd7;

    always @* begin
        case (op)
            ALU_ADD: y = a + b;
            ALU_SUB: y = a - b;
            ALU_AND: y = a & b;
            ALU_OR : y = a | b;
            ALU_XOR: y = a ^ b;
            ALU_NOT: y = ~a;
            ALU_SHL: y = a << b[3:0];
            ALU_SHR: y = a >> b[3:0];
            default: y = 16'h0000;   // все 8 кодов перечислены; default — защита от latch
        endcase
    end

    assign eq  = (a == b);
    assign ltu = (a <  b);
endmodule
