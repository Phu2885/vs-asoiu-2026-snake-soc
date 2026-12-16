// =============================================================================
// tb_diff — тестбенч для дифференциального теста «RTL против модели ISA».
// Образ ROM и (необязательно) начальное содержимое RAM задаются плюсаргументами:
//     vvp tb_diff.vvp +rom=prog.bin [+ram=data.bin] [+keys=N] [+maxcyc=N]
// Прогон идёт до HALT (JUMP на себя), затем печатается итоговое состояние:
//     CYC n / REG i hhhh / RAM i hhhh (все 256) / LED hh / VRAM hhhhhhhhhhhhhhhh
// Сравнением с tools/isa_sim.py занимается tools/diff_test.py.
// =============================================================================
`timescale 1ns/1ps

module tb_diff;
    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;

    reg  [4:0]  keys = 5'd0;
    wire [7:0]  led;
    wire [63:0] vram;

    SoC_Top #(.ROM_FILE("asm/gcd_machine.bin"), .TICK_DIV(256)) dut (
        .clk(clk), .rst(rst), .keys_in(keys), .led_out(led), .vram_out(vram));

    wire halted = (dut.core.u_cu.state == 2'd1) &&
                  (dut.core.ir[15:12] == 4'hA) && (dut.core.ir[11:0] == dut.core.pc);

    reg [1023:0] rom_name, ram_name;
    integer maxcyc, kv, i, cyc;

    initial begin
        if (!$value$plusargs("rom=%s", rom_name)) begin $display("нет +rom="); $finish; end
        if (!$value$plusargs("maxcyc=%d", maxcyc)) maxcyc = 2000000;
        if ($value$plusargs("keys=%d", kv)) keys = kv[4:0];
        for (i = 0; i < 4096; i = i + 1) dut.mem.rom[i] = 16'h0000;
        for (i = 0; i < 256;  i = i + 1) dut.mem.ram[i] = 16'h0000;
        $readmemb(rom_name, dut.mem.rom);
        if ($value$plusargs("ram=%s", ram_name)) $readmemb(ram_name, dut.mem.ram);
        repeat (3) @(negedge clk);
        rst = 1'b0;
        cyc = 0;
        while (!halted && cyc < maxcyc) begin
            @(posedge clk);
            #1;
            cyc = cyc + 1;
        end
        @(negedge clk);
        $display("CYC %0d %0d", cyc, halted);
        for (i = 0; i < 8; i = i + 1)
            $display("REG %0d %04h", i, dut.core.u_rf.regs[i]);
        for (i = 0; i < 256; i = i + 1)
            $display("RAM %0d %04h", i, dut.mem.ram[i]);
        $display("LED %02h", led);
        $display("VRAM %016h", vram);
        $finish;
    end
endmodule
