// =============================================================================
// LFSR16 — аппаратный генератор псевдослучайных чисел для кастомной команды
// RAND (в задании: RAND_GEN). Полином x^16 + x^14 + x^13 + x^11 + 1
// (Fibonacci, максимальный период 65535). Начальное значение 0xACE1.
//
// По en=1 на фронте clk регистр делает один шаг; команда RAND rd читает
// значение q ДО шага (первый RAND вернёт 0xACE1).
// =============================================================================
`timescale 1ns/1ps

module LFSR16 (
    input  wire        clk,
    input  wire        rst,
    input  wire        en,
    output wire [15:0] q_out
);
    reg [15:0] q;
    wire fb = q[15] ^ q[13] ^ q[12] ^ q[10];

    always @(posedge clk) begin
        if (rst)
            q <= 16'hACE1;
        else if (en)
            q <= {q[14:0], fb};
    end

    assign q_out = q;
endmodule
