// =============================================================================
// CPU_Core — процессорное ядро: Program_Counter, Register_File, ALU, LFSR16,
// Control_Unit и регистр команд ir. Гарвардская архитектура: ROM команд
// (rom_addr/rom_data) и шина данных (mem_*) разделены.
// =============================================================================
`timescale 1ns/1ps

module CPU_Core (
    input  wire        clk,
    input  wire        rst,

    // шина команд (ROM читается асинхронно по pc)
    output wire [11:0] rom_addr,
    input  wire [15:0] rom_data,

    // шина данных (RAM: запись синхронная, чтение с задержкой в 1 такт)
    output wire [15:0] mem_addr,
    output wire [15:0] mem_wdata,
    output wire        mem_we,
    input  wire [15:0] mem_rdata
);
    reg  [15:0] ir;
    wire [15:0] rdata_a, rdata_b, alu_y, lfsr_q, wb_data, alu_b;
    wire        eq, ltu;

    wire        ir_we, pc_we, reg_we, lfsr_en;
    wire [1:0]  pc_sel, wb_sel, b_sel;
    wire [2:0]  alu_op;
    wire [11:0] pc;

    // ---- регистр команд ------------------------------------------------------
    always @(posedge clk) begin
        if (rst)        ir <= 16'h0000;
        else if (ir_we) ir <= rom_data;
    end

    // ---- выбор адресов чтения регистров по типу команды ----------------------
    wire [3:0] op        = ir[15:12];
    wire       is_branch = (op == 4'hB) || (op == 4'hC) || (op == 4'hD);
    wire       is_store  = (op == 4'h9);
    wire [2:0] raddr_a   = is_branch ? ir[11:9] : ir[8:6];
    wire [2:0] raddr_b   = is_branch ? ir[8:6]  :
                           is_store  ? ir[11:9] : ir[5:3];

    // ---- операнд B АЛУ -------------------------------------------------------
    assign alu_b = (b_sel == 2'd1) ? {{10{ir[5]}}, ir[5:0]} :   // imm6 со знаком
                   (b_sel == 2'd2) ? {12'h000, ir[3:0]}      :   // shamt
                                     rdata_b;                    // регистр rs2

    // ---- данные для записи в регистр -----------------------------------------
    assign wb_data = (wb_sel == 2'd1) ? mem_rdata       :
                     (wb_sel == 2'd2) ? {7'h00, ir[8:0]} :       // imm9 без знака
                     (wb_sel == 2'd3) ? lfsr_q          :
                                        alu_y;

    // ---- экземпляры -----------------------------------------------------------
    Program_Counter u_pc (
        .clk(clk), .rst(rst), .pc_we(pc_we), .pc_sel(pc_sel),
        .jump_addr(ir[11:0]), .branch_off(ir[5:0]), .pc(pc)
    );

    Register_File u_rf (
        .clk(clk), .rst(rst), .we(reg_we), .waddr(ir[11:9]), .wdata(wb_data),
        .raddr_a(raddr_a), .raddr_b(raddr_b), .rdata_a(rdata_a), .rdata_b(rdata_b)
    );

    ALU u_alu (
        .a(rdata_a), .b(alu_b), .op(alu_op), .y(alu_y), .eq(eq), .ltu(ltu)
    );

    LFSR16 u_lfsr (
        .clk(clk), .rst(rst), .en(lfsr_en), .q_out(lfsr_q)
    );

    Control_Unit u_cu (
        .clk(clk), .rst(rst), .ir(ir), .eq(eq), .ltu(ltu),
        .ir_we(ir_we), .pc_we(pc_we), .pc_sel(pc_sel), .reg_we(reg_we),
        .wb_sel(wb_sel), .alu_op(alu_op), .b_sel(b_sel),
        .mem_we(mem_we), .lfsr_en(lfsr_en)
    );

    // ---- выходы ----------------------------------------------------------------
    assign rom_addr  = pc;
    assign mem_addr  = alu_y;      // для LOAD/STORE: rs1 + imm6
    assign mem_wdata = rdata_b;    // для STORE: регистр данных (ir[11:9])
endmodule
