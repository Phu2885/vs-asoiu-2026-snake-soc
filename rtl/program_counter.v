// =============================================================================
// Program_Counter — счётчик команд, 12 бит (адресует 4096 слов ROM).
//
// pc_sel:  0  pc <- pc + 1
//          1  pc <- jump_addr                      (JUMP, абсолютный адрес)
//          2  pc <- pc + 1 + sign_ext(branch_off)  (BEQ/BNE/BLTU, относительно
//                                                   следующей команды)
// Сброс синхронный, активный уровень 1: pc <- 0.
// =============================================================================
`timescale 1ns/1ps

module Program_Counter (
    input  wire        clk,
    input  wire        rst,
    input  wire        pc_we,
    input  wire [1:0]  pc_sel,
    input  wire [11:0] jump_addr,
    input  wire [5:0]  branch_off,
    output reg  [11:0] pc
);
    wire [11:0] pc_plus1  = pc + 12'd1;
    wire [11:0] br_target = pc_plus1 + {{6{branch_off[5]}}, branch_off};

    always @(posedge clk) begin
        if (rst) begin
            pc <= 12'd0;
        end else if (pc_we) begin
            case (pc_sel)
                2'd1:    pc <= jump_addr;
                2'd2:    pc <= br_target;
                default: pc <= pc_plus1;
            endcase
        end
    end
endmodule
