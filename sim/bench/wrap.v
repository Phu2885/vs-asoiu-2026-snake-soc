// Обёртка для замера скорости: тактовый сигнал генерирует Verilog, а не cocotb.
`timescale 1ns/1ps
module wrap;
    reg clk = 0; reg rst = 1;
    always #5 clk = ~clk;
    SoC_Top #(.ROM_FILE("asm/gcd_machine.bin"), .RAM_FILE("asm/gcd_data.bin")) dut (.clk(clk), .rst(rst));
endmodule
