// =============================================================================
// tb_lfsr — самопроверка генератора LFSR16 (кастомная команда RAND).
// Проверяется: начальное значение 0xACE1; первые значения совпадают с эталонной последовательностью
// (считается здесь же по полиному x^16+x^14+x^13+x^11+1); максимальный период 65535; нулевое состояние
// не встречается; en=0 удерживает значение; сброс возвращает 0xACE1.
// =============================================================================
`timescale 1ns/1ps

module tb_lfsr;
    reg clk = 1'b0, rst = 1'b1, en = 1'b0;
    wire [15:0] q;
    always #5 clk = ~clk;
    LFSR16 dut (.clk(clk), .rst(rst), .en(en), .q_out(q));

    integer i, errors, period, zeros;
    reg [15:0] ref_q, start;

    initial begin
        errors = 0; zeros = 0;
        repeat (2) @(negedge clk);
        if (q !== 16'hACE1) begin errors = errors + 1; $display("FAIL: начальное значение %04h", q); end
        rst = 1'b0;
        // en=0: значение не меняется
        repeat (5) @(negedge clk);
        if (q !== 16'hACE1) begin errors = errors + 1; $display("FAIL: en=0, а значение изменилось"); end
        // эталон: те же шаги, считаемые независимо от RTL
        ref_q = 16'hACE1;
        en = 1'b1;
        start = q;
        period = 0;
        for (i = 0; i < 70000; i = i + 1) begin
            @(negedge clk);
            ref_q = {ref_q[14:0], ref_q[15] ^ ref_q[13] ^ ref_q[12] ^ ref_q[10]};
            if (q !== ref_q) begin
                errors = errors + 1;
                if (errors < 5) $display("FAIL: шаг %0d: RTL %04h, эталон %04h", i, q, ref_q);
            end
            if (q == 16'h0000) zeros = zeros + 1;
            if (q == start && period == 0) period = i + 1;
        end
        $display("период = %0d (ожидается 65535), нулевых состояний: %0d", period, zeros);
        if (period != 65535) errors = errors + 1;
        if (zeros != 0)      errors = errors + 1;
        en = 1'b0;
        repeat (3) @(negedge clk);
        rst = 1'b1;
        @(negedge clk); @(negedge clk);
        if (q !== 16'hACE1) begin errors = errors + 1; $display("FAIL: после сброса %04h", q); end
        $display("RESULT: %s", errors == 0 ? "PASS" : "FAIL");
        $finish;
    end
endmodule
