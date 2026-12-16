// =============================================================================
// tb_gcd — самопроверяющийся тестбенч: программа НОД из ROM на SoC_Top.
//
// 1) Демо-прогон: данные A=12, B=18 грузятся в RAM через $readmemb (gcd_data.bin).
//    Для него пишется VCD (sim/out/gcd.vcd) — временные диаграммы для отчёта.
// 2) Регрессия: направленные случаи + случайные пары. Для каждой пары сброс,
//    запись A,B в RAM, запуск, ожидание HALT, сравнение RAM[2] с эталонной
//    функцией gcd_ref. Тактирование и сброс подаются автоматически.
// Итог одной строкой:  RESULT: PASS n/n   либо   RESULT: FAIL ...
// =============================================================================
`timescale 1ns/1ps

module tb_gcd;
    parameter MAX_CYCLES = 2000000;   // лимит тактов на один прогон (защита от зацикливания)

    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;                       // 100 МГц

    SoC_Top #(.ROM_FILE("asm/gcd_machine.bin"),
              .RAM_FILE("asm/gcd_data.bin")) dut (.clk(clk), .rst(rst), .keys_in(5'd0), .led_out(), .vram_out());

    // HALT = команда JUMP на саму себя, находящаяся в фазе EXEC (state==1)
    wire halted = (dut.core.u_cu.state == 2'd1) &&
                  (dut.core.ir == {4'hA, dut.core.pc});

    // Сигналы для временных диаграмм: Icarus не пишет массивы в VCD,
    // поэтому r1, r2 и RAM[2] выводятся отдельными проводами.
    wire [15:0] r1   = dut.core.u_rf.regs[1];
    wire [15:0] r2   = dut.core.u_rf.regs[2];
    wire [15:0] ram2 = dut.mem.ram[2];

    integer tests = 0, errors = 0;
    integer cycles_last = 0;
    integer total_cycles = 0;
    integer seed = 32'h2026_0025;

    // эталон: алгоритм Евклида с делением
    function [15:0] gcd_ref(input [15:0] a, input [15:0] b);
        reg [15:0] x, y, t;
        begin
            x = a; y = b;
            while (y != 0) begin
                t = x % y; x = y; y = t;
            end
            gcd_ref = x;
        end
    endfunction

    // один прогон; a,b задаются обращением к RAM (кроме демо)
    task run_case(input [15:0] a, input [15:0] b, input verbose);
        reg [15:0] expected, got;
        integer cyc;
        begin
            expected = gcd_ref(a, b);
            @(negedge clk);
            rst = 1'b1;
            dut.mem.ram[0] = a;
            dut.mem.ram[1] = b;
            dut.mem.ram[2] = 16'hFFFF;
            repeat (2) @(negedge clk);
            rst = 1'b0;
            cyc = 0;
            while (!halted && cyc < MAX_CYCLES) begin
                @(posedge clk);
                cyc = cyc + 1;
            end
            @(negedge clk);
            got = dut.mem.ram[2];
            tests = tests + 1;
            cycles_last = cyc;
            total_cycles = total_cycles + cyc;
            if (cyc >= MAX_CYCLES || got !== expected) begin
                errors = errors + 1;
                $display("FAIL gcd(%0d,%0d): got %0d, expected %0d, cycles=%0d",
                         a, b, got, expected, cyc);
            end else if (verbose) begin
                $display("ok   gcd(%0d,%0d) = %0d   (%0d тактов)", a, b, got, cyc);
            end
        end
    endtask

    integer i;
    reg [15:0] ra, rb;

    initial begin
        $dumpfile("sim/out/gcd.vcd");
        $dumpvars(0, tb_gcd);

        // ---- 1. демо-прогон на данных из gcd_data.bin (для VCD) -------------
        repeat (3) @(negedge clk);
        rst = 1'b0;
        begin : demo
            integer cyc;
            cyc = 0;
            while (!halted && cyc < MAX_CYCLES) begin @(posedge clk); cyc = cyc + 1; end
            @(negedge clk);
            $display("DEMO gcd(12,18): RAM[2] = %0d (ожидалось 6), тактов: %0d",
                     dut.mem.ram[2], cyc);
            tests = tests + 1;
            if (dut.mem.ram[2] !== 16'd6) errors = errors + 1;
        end
        $dumpoff;                                   // дальше VCD не пишем (объём)

        // ---- 2. направленные случаи -----------------------------------------
        run_case(12, 18, 1);   run_case(18, 12, 1);
        run_case(0, 0, 1);     run_case(0, 7, 1);    run_case(7, 0, 1);
        run_case(1, 1, 1);     run_case(1, 100, 1);  run_case(100, 1, 1);
        run_case(17, 5, 1);    run_case(48, 36, 1);  run_case(7, 7, 1);
        run_case(65535, 65535, 1);
        run_case(65535, 255, 1);
        run_case(60000, 40000, 1);                  // числа > 32767: беззнаковое сравнение
        run_case(40000, 60000, 1);
        run_case(32768, 49152, 1);
        run_case(46368, 28657, 1);                  // соседние числа Фибоначчи, НОД=1
        run_case(65535, 1, 1);                      // худший случай по числу итераций

        // ---- 3. случайные пары ------------------------------------------------
        for (i = 0; i < 300; i = i + 1) begin       // малые значения 0..2047
            ra = $random(seed) & 16'h07FF;
            rb = $random(seed) & 16'h07FF;
            run_case(ra, rb, 0);
        end
        for (i = 0; i < 100; i = i + 1) begin       // полные 16 бит
            ra = $random(seed);
            rb = $random(seed);
            run_case(ra, rb, 0);
        end

        $display("-----------------------------------------------------------");
        $display("всего тактов: %0d, прогонов: %0d", total_cycles, tests);
        if (errors == 0) $display("RESULT: PASS %0d/%0d", tests, tests);
        else             $display("RESULT: FAIL %0d ошибок из %0d", errors, tests);
        $finish;
    end
endmodule
