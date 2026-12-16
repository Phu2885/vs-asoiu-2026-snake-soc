// =============================================================================
// Control_Unit — конечный автомат (FSM) управления многотактовым ядром.
//
// Состояния:
//   S_FETCH : ir <- ROM[pc]                                    (1 такт)
//   S_EXEC  : декодирование и выполнение, запись результата,    (1 такт)
//             обновление pc; для LOAD — выдача адреса в RAM
//   S_LOAD  : только для LOAD: данные RAM готовы, пишем в rd    (1 такт)
// CPI: 2 такта на все команды, 3 такта на LOAD.
//
// Формат команды (16 бит), op = ir[15:12]:
//   R-тип   op | rd[11:9] | rs1[8:6] | rs2[5:3] | 000     ADD SUB AND OR XOR NOT
//   I-тип   op | rd[11:9] | rs1[8:6] | imm6[5:0]  (sign)  ADDI LOAD STORE(rd=данные)
//   LDI     op | rd[11:9] | imm9[8:0]  (zero-extend)
//   JUMP    op | addr12[11:0]
//   Branch  op | rs1[11:9] | rs2[8:6] | off6[5:0] (sign)  BEQ BNE BLTU
//   SHIFT   op | rd[11:9] | rs1[8:6] | dir[5] | 0 | shamt[3:0]
//   RAND    op | rd[11:9] | 000000000
// =============================================================================
`timescale 1ns/1ps

module Control_Unit (
    input  wire        clk,
    input  wire        rst,
    input  wire [15:0] ir,
    input  wire        eq,
    input  wire        ltu,

    output reg         ir_we,
    output reg         pc_we,
    output reg  [1:0]  pc_sel,      // 0 +1, 1 JUMP, 2 BRANCH
    output reg         reg_we,
    output reg  [1:0]  wb_sel,      // 0 ALU, 1 память, 2 imm9, 3 LFSR
    output reg  [2:0]  alu_op,
    output reg  [1:0]  b_sel,       // 0 регистр rs2, 1 imm6 (sign), 2 shamt
    output reg         mem_we,
    output reg         lfsr_en
);
    // ---- коды операций -----------------------------------------------------
    localparam [3:0] OP_ADD = 4'h0, OP_SUB = 4'h1, OP_AND = 4'h2, OP_OR  = 4'h3,
                     OP_XOR = 4'h4, OP_NOT = 4'h5, OP_ADDI = 4'h6, OP_LDI = 4'h7,
                     OP_LOAD = 4'h8, OP_STORE = 4'h9, OP_JUMP = 4'hA,
                     OP_BEQ = 4'hB, OP_BNE = 4'hC, OP_BLTU = 4'hD,
                     OP_SHIFT = 4'hE, OP_RAND = 4'hF;

    localparam [1:0] S_FETCH = 2'd0, S_EXEC = 2'd1, S_LOAD = 2'd2;

    localparam [1:0] PC_INC = 2'd0, PC_JUMP = 2'd1, PC_BRANCH = 2'd2;
    localparam [1:0] WB_ALU = 2'd0, WB_MEM = 2'd1, WB_IMM9 = 2'd2, WB_LFSR = 2'd3;
    localparam [1:0] B_REG = 2'd0, B_IMM6 = 2'd1, B_SHAMT = 2'd2;

    localparam [2:0] ALU_ADD = 3'd0, ALU_SUB = 3'd1, ALU_AND = 3'd2, ALU_OR = 3'd3,
                     ALU_XOR = 3'd4, ALU_NOT = 3'd5, ALU_SHL = 3'd6, ALU_SHR = 3'd7;

    reg [1:0] state, next_state;
    wire [3:0] op = ir[15:12];

    // ---- регистр состояния (синхронный сброс) -------------------------------
    always @(posedge clk) begin
        if (rst) state <= S_FETCH;
        else     state <= next_state;
    end

    // ---- комбинационная логика: управляющие сигналы и next_state -----------
    always @* begin
        // значения по умолчанию — исключают защёлки
        ir_we      = 1'b0;
        pc_we      = 1'b0;
        pc_sel     = PC_INC;
        reg_we     = 1'b0;
        wb_sel     = WB_ALU;
        alu_op     = ALU_ADD;
        b_sel      = B_REG;
        mem_we     = 1'b0;
        lfsr_en    = 1'b0;
        next_state = S_FETCH;

        case (state)
            S_FETCH: begin
                ir_we      = 1'b1;
                next_state = S_EXEC;
            end

            S_EXEC: begin
                pc_we = 1'b1;               // pc продвигается в каждой команде
                case (op)
                    OP_ADD:  begin alu_op = ALU_ADD; reg_we = 1'b1; end
                    OP_SUB:  begin alu_op = ALU_SUB; reg_we = 1'b1; end
                    OP_AND:  begin alu_op = ALU_AND; reg_we = 1'b1; end
                    OP_OR:   begin alu_op = ALU_OR;  reg_we = 1'b1; end
                    OP_XOR:  begin alu_op = ALU_XOR; reg_we = 1'b1; end
                    OP_NOT:  begin alu_op = ALU_NOT; reg_we = 1'b1; end
                    OP_ADDI: begin alu_op = ALU_ADD; b_sel = B_IMM6; reg_we = 1'b1; end
                    OP_LDI:  begin wb_sel = WB_IMM9; reg_we = 1'b1; end
                    OP_LOAD: begin
                        alu_op     = ALU_ADD;   // адрес = rs1 + imm6
                        b_sel      = B_IMM6;
                        next_state = S_LOAD;    // данные придут в следующем такте
                    end
                    OP_STORE: begin
                        alu_op = ALU_ADD;       // адрес = rs1 + imm6
                        b_sel  = B_IMM6;
                        mem_we = 1'b1;
                    end
                    OP_JUMP: pc_sel = PC_JUMP;
                    OP_BEQ:  if (eq)   pc_sel = PC_BRANCH;
                    OP_BNE:  if (!eq)  pc_sel = PC_BRANCH;
                    OP_BLTU: if (ltu)  pc_sel = PC_BRANCH;
                    OP_SHIFT: begin
                        alu_op = ir[5] ? ALU_SHR : ALU_SHL;
                        b_sel  = B_SHAMT;
                        reg_we = 1'b1;
                    end
                    OP_RAND: begin
                        wb_sel  = WB_LFSR;
                        reg_we  = 1'b1;
                        lfsr_en = 1'b1;
                    end
                    default: ;
                endcase
            end

            S_LOAD: begin
                wb_sel     = WB_MEM;
                reg_we     = 1'b1;
                next_state = S_FETCH;
            end

            default: next_state = S_FETCH;
        endcase
    end
endmodule
