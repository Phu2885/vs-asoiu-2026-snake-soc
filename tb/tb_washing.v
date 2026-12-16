// =============================================================================
// tb_washing — самопроверяющийся тестбенч программы стиралки (asm/washing.bin).
//   1. После сброса LED = 0 (ожидание).
//   2. Нажатие START -> последовательно LED = 01, 02, 04, 08, затем 80 («готово»);
//      длительность шагов 3, 6, 3, 4 «секунды» (по 100 тиков) измеряется по тактам.
//   3. «Готово» держится, пока не нажат START.
//   4. Второй запуск и отмена повторным нажатием START посреди вращения -> LED = 0,
//      после отмены цикл можно запустить снова.
// Итог одной строкой:  RESULT: PASS  либо  RESULT: FAIL ...
// Временные диаграммы: sim/out/washing.vcd (keys, led, tick; тактовый сигнал не пишется).
// =============================================================================
`timescale 1ns/1ps

module tb_washing;
    parameter TICK_DIV = 256;
    localparam SEC = 100;                       // как .equ SEC в washing.asm

    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;

    reg  [4:0]  keys = 5'd0;
    wire [7:0]  led;
    wire [63:0] vram;
    wire [15:0] tick = dut.mem.u_mmio.tick;

    SoC_Top #(.ROM_FILE("asm/washing.bin"), .TICK_DIV(TICK_DIV)) dut (
        .clk(clk), .rst(rst), .keys_in(keys), .led_out(led), .vram_out(vram));

    integer cycles = 0;
    always @(posedge clk) cycles <= cycles + 1;

    integer errors = 0;

    task press(input integer n);                // клавиша START удерживается n тактов
        begin
            @(negedge clk); keys = 5'd16;
            repeat (n) @(negedge clk);
            keys = 5'd0;
        end
    endtask

    // ждать, пока led станет равен v (таймаут max тактов); возвращает момент в cycles
    integer t_seen;
    task wait_led(input [7:0] v, input integer max);
        integer n;
        begin
            n = 0;
            while (led !== v && n < max) begin @(negedge clk); n = n + 1; end
            t_seen = cycles;
            if (led !== v) begin
                errors = errors + 1;
                $display("FAIL: LED не стал %02h за %0d тактов (сейчас %02h)", v, max, led);
            end
        end
    endtask

    // шаг должен длиться ожидаемое число тиков (допуск ±2 тика)
    integer t_start;
    task check_step(input [7:0] v, input integer ticks);
        integer dur, exp_c;
        begin
            wait_led(v, 3000000);
            t_start = t_seen;
            while (led === v) @(negedge clk);
            dur   = cycles - t_start;
            exp_c = ticks * TICK_DIV;
            if (dur < exp_c - 2 * TICK_DIV || dur > exp_c + 2 * TICK_DIV) begin
                errors = errors + 1;
                $display("FAIL: LED=%02h длился %0d тиков, ожидалось %0d", v, dur / TICK_DIV, ticks);
            end else
                $display("ok   LED=%02h  длительность %0d тиков (ожидалось %0d)", v, dur / TICK_DIV, ticks);
        end
    endtask

    initial begin
        $dumpfile("sim/out/washing.vcd");
        $dumpvars(0, keys, led, tick);

        repeat (3) @(negedge clk);
        rst = 1'b0;
        repeat (200) @(negedge clk);
        if (led !== 8'h00) begin errors = errors + 1; $display("FAIL: в ожидании LED=%02h, нужно 00", led); end
        else $display("ok   ожидание: LED=00");

        // ---- полный цикл -------------------------------------------------------
        $display("--- запуск 1: полный цикл ---");
        press(3000);
        check_step(8'h01, 3 * SEC);
        check_step(8'h02, 6 * SEC);
        check_step(8'h04, 3 * SEC);
        check_step(8'h08, 4 * SEC);
        repeat (50) @(negedge clk);
        if (led !== 8'h80) begin errors = errors + 1; $display("FAIL: после цикла LED=%02h, нужно 80", led); end
        else $display("ok   цикл завершён: LED=80 («готово»)");
        repeat (5000) @(negedge clk);
        if (led !== 8'h80) begin errors = errors + 1; $display("FAIL: «готово» не удерживается"); end
        else $display("ok   «готово» удерживается до нового запуска");
        $dumpoff;

        // ---- отмена ---------------------------------------------------------------
        $display("--- запуск 2: отмена повторным нажатием START ---");
        press(3000);
        wait_led(8'h01, 100000);
        wait_led(8'h02, 3 * SEC * TICK_DIV * 2);
        repeat (50 * TICK_DIV) @(negedge clk);          // посреди вращения
        press(3000);
        repeat (100) @(negedge clk);
        if (led !== 8'h00) begin errors = errors + 1; $display("FAIL: после отмены LED=%02h, нужно 00", led); end
        else $display("ok   отмена: LED=00");
        $display("--- запуск 3: после отмены цикл стартует заново ---");
        press(3000);
        wait_led(8'h01, 100000);
        if (led === 8'h01) $display("ok   новый запуск после отмены");

        $display("-----------------------------------------------------------");
        if (errors == 0) $display("RESULT: PASS");
        else             $display("RESULT: FAIL %0d ошибок", errors);
        $finish;
    end
endmodule
