// =============================================================================
// tb_snake_test — проверка прошивки «Змейка» на RTL (не игра, а тест правил).
// Сценарий нажатий — файл +keyfile=<hex, по одному значению KEYS на ход>. На каждой выборке команды
// по адресу +stepgo=<адрес> (начало обработки очередного хода) тестбенч печатает кадр VRAM
// «F hhhhhhhhhhhhhhhh» и выставляет клавиши следующего хода; при выходе на +gameover=<адрес> печатает
// последний кадр и «END 1». Если сценарий исчерпан раньше — «END 0». Сравнение с эталонной моделью
// игры (tests/snake_ref.py) выполняет tests/test_snake_rtl.py.
// =============================================================================
`timescale 1ns/1ps

module tb_snake_test;
    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;

    reg  [4:0]  keys = 5'd0;
    wire [7:0]  led;
    wire [63:0] vram;

    SoC_Top #(.ROM_FILE("asm/gcd_machine.bin"), .TICK_DIV(256)) dut (
        .clk(clk), .rst(rst), .keys_in(keys), .led_out(led), .vram_out(vram));

    reg [1023:0] rom_name, ram_name, key_name, vcd_name;
    reg [7:0]    keyv [0:65535];
    integer nkeys, stepgo, gameover, maxcyc, i, cyc, n;

    wire fetch = (dut.core.u_cu.state == 2'd0);
    // «последняя запись на шину данных» — только для диаграмм (в VCD нет шумящей шины)
    reg [15:0] wr_addr = 16'h0000, wr_data = 16'h0000;
    always @(posedge clk) if (dut.mem_we) begin wr_addr <= dut.mem_addr; wr_data <= dut.mem_wdata; end
    wire [11:0] pc = dut.core.pc;

    initial begin
        if (!$value$plusargs("rom=%s", rom_name))     begin $display("нет +rom=");     $finish; end
        if (!$value$plusargs("keyfile=%s", key_name)) begin $display("нет +keyfile="); $finish; end
        if (!$value$plusargs("nkeys=%d", nkeys))      begin $display("нет +nkeys=");   $finish; end
        if (!$value$plusargs("stepgo=%d", stepgo))    begin $display("нет +stepgo=");  $finish; end
        if (!$value$plusargs("gameover=%d", gameover)) begin $display("нет +gameover="); $finish; end
        if (!$value$plusargs("maxcyc=%d", maxcyc))    maxcyc = 100000000;
        for (i = 0; i < 4096; i = i + 1) dut.mem.rom[i] = 16'h0000;
        for (i = 0; i < 256;  i = i + 1) dut.mem.ram[i] = 16'h0000;
        for (i = 0; i < 65536; i = i + 1) keyv[i] = 8'h00;
        $readmemb(rom_name, dut.mem.rom);
        if ($value$plusargs("ram=%s", ram_name)) $readmemb(ram_name, dut.mem.ram);
        $readmemh(key_name, keyv);
        keys = keyv[0][4:0];
        n = 0;
        if ($value$plusargs("vcd=%s", vcd_name)) begin       // необязательный дамп для диаграмм отчёта
            $dumpfile(vcd_name);
            $dumpvars(0, dut.core.pc, dut.core.ir, dut.core.u_cu.state, dut.mem_we, wr_addr, wr_data,
                         keys, led, vram);
        end
        repeat (3) @(negedge clk);
        rst = 1'b0;
        cyc = 0;
        while (cyc < maxcyc) begin
            @(posedge clk);
            #1;
            cyc = cyc + 1;
            if (fetch && pc == stepgo[11:0]) begin
                $display("F %016h", vram);
                n = n + 1;
                if (n > nkeys) begin $display("END 0 %0d", cyc); $finish; end
                keys = (n < nkeys) ? keyv[n][4:0] : 5'd0;
            end
            if (fetch && pc == gameover[11:0]) begin
                $display("F %016h", vram);
                $display("END 1 %0d", cyc);
                $finish;
            end
        end
        $display("END 2 %0d", cyc);   // тайм-аут
        $finish;
    end
endmodule
