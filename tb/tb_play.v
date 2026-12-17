// =============================================================================
// tb_play — интерактивный мост «клавиатура -> SoC -> экран» (оценка 5).
//
// Тестбенч — «внешний мир» процессорного ядра. Он работает покадрово и общается с программой
// tools/play.py через стандартные ввод/вывод (двунаправленный канал, без VPI и cocotb):
//   вход  (stdin):  по одному символу на кадр — нажатая клавиша или '.', если клавиш нет
//                     w a s d  -> KEYS[0..3]  (вверх, влево, вниз, вправо)
//                     пробел или x -> KEYS[4]  (старт/действие)      q -> выход
//   выход (stdout): на каждый кадр одна строка  «F <VRAM 16 hex> <LED 2 hex> <TICK 4 hex>»
// Кадр = +cpf тактов clk (по умолчанию 1280 = 5 тиков, т.е. 20 кадров/с при 100 тик/с).
// После кадра при необходимости достраиваются такты, пока идёт перерисовка VRAM (аналог вертикальной
// синхронизации): кадр отдаётся, когда +settle тактов в VRAM ничего не менялось, но не более +maxext
// дополнительных тактов. Так на экране не бывает «рваных» кадров из середины хода.
// Параметры: +rom=файл.bin [+ram=файл.bin] [+cpf=N] [+settle=N] [+maxext=N] [+div=N] [+dbg]
// =============================================================================
`timescale 1ns/1ps

module tb_play;
    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;

    reg  [4:0]  keys = 5'd0;
    wire [7:0]  led;
    wire [63:0] vram;

    SoC_Top #(.ROM_FILE("asm/gcd_machine.bin"), .TICK_DIV(256)) dut (
        .clk(clk), .rst(rst), .keys_in(keys), .led_out(led), .vram_out(vram));

    reg [1023:0] rom_name, ram_name;
    integer cpf, settle, maxext, i, ch, cyc, last_change, ext, dbg_on;
    reg [63:0] prev_vram;

    task step_clk;
        begin
            @(posedge clk);
            #1;
            cyc = cyc + 1;
            if (vram !== prev_vram) begin
                if (dbg_on) $display("D vram-change cyc=%0d gap=%0d", cyc, cyc - last_change);
                prev_vram = vram;
                last_change = cyc;
            end
        end
    endtask

    initial begin
        if (!$value$plusargs("rom=%s", rom_name)) begin $display("нет +rom="); $finish; end
        if (!$value$plusargs("cpf=%d", cpf))       cpf    = 1280;
        if (!$value$plusargs("settle=%d", settle)) settle = 700;
        if (!$value$plusargs("maxext=%d", maxext)) maxext = 1500;
        dbg_on = $test$plusargs("dbg");
        for (i = 0; i < 4096; i = i + 1) dut.mem.rom[i] = 16'h0000;
        for (i = 0; i < 256;  i = i + 1) dut.mem.ram[i] = 16'h0000;
        $readmemb(rom_name, dut.mem.rom);
        if ($value$plusargs("ram=%s", ram_name)) $readmemb(ram_name, dut.mem.ram);
        repeat (3) @(negedge clk);
        rst = 1'b0;
        cyc = 0; last_change = 0; prev_vram = vram;
        $display("READY");
        $fflush;
        forever begin
            ch = $fgetc(32'h8000_0000);               // stdin; блокирует до прихода символа
            if (ch < 0 || ch == "q" || ch == "Q") begin
                $display("BYE %0d", cyc);
                $finish;
            end
            case (ch)
                "w", "W": keys = 5'b00001;
                "a", "A": keys = 5'b00010;
                "s", "S": keys = 5'b00100;
                "d", "D": keys = 5'b01000;
                " ", "x", "X": keys = 5'b10000;
                default:  keys = 5'b00000;
            endcase
            for (i = 0; i < cpf; i = i + 1) step_clk;
            ext = 0;
            while ((cyc - last_change) < settle && ext < maxext) begin
                step_clk;
                ext = ext + 1;
            end
            // 4-е поле — ячейка RAM[6] (V_APPLE змейки): позиция яблока 0..63, чтобы окно рисовало его красным
            $display("F %016h %02h %04h %04h", vram, led, dut.mem.u_mmio.tick, dut.mem.ram[6]);
            $fflush;
        end
    end
endmodule
