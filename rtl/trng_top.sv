// trng_top.sv
// Top-level TRNG wrapper.
// Provides bit-level and byte-level interfaces, warmup logic, and status.
// Synthesizable for FPGA; osc_inject port used only in Verilator simulation.

module trng_top #(
    parameter NUM_OSCILLATORS = 8,
    parameter SAMPLE_DIVIDER  = 32,
    parameter WARMUP_CYCLES   = 1024   // reduced for simulation speed
) (
    input  logic                       clk,
    input  logic                       rst_n,       // active-low reset
    input  logic                       enable,
    input  logic [NUM_OSCILLATORS-1:0] osc_inject,  // jitter injection (sim)

    // Bit-level output
    output logic                       random_bit,
    output logic                       bit_valid,

    // Byte-level output
    output logic [7:0]                 random_byte,
    output logic                       byte_valid,

    // Status
    output logic [31:0]                bits_generated,
    output logic                       active        // high after warmup
);

    // --- Internal signals ---
    logic core_bit;
    logic core_valid;

    // --- Warmup counter ---
    localparam WU_W = $clog2(WARMUP_CYCLES + 1);
    logic [WU_W-1:0] warmup_cnt;
    logic warmup_done;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            warmup_cnt  <= 0;
            warmup_done <= 1'b0;
        end else if (enable && !warmup_done) begin
            if (warmup_cnt == WARMUP_CYCLES - 1)
                warmup_done <= 1'b1;
            else
                warmup_cnt <= warmup_cnt + 1'b1;
        end else if (!enable) begin
            warmup_cnt  <= 0;
            warmup_done <= 1'b0;
        end
    end

    assign active = enable & warmup_done;

    // --- Core instantiation ---
    trng_core #(
        .NUM_OSCILLATORS (NUM_OSCILLATORS),
        .SAMPLE_DIVIDER  (SAMPLE_DIVIDER)
    ) u_core (
        .clk        (clk),
        .rst_n      (rst_n),
        .enable     (active),
        .osc_inject (osc_inject),
        .random_bit (core_bit),
        .valid      (core_valid)
    );

    // --- Bit output (registered) ---
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            random_bit <= 1'b0;
            bit_valid  <= 1'b0;
        end else begin
            random_bit <= core_bit;
            bit_valid  <= core_valid;
        end
    end

    // --- Byte accumulator ---
    logic [6:0] byte_shift;  // only need 7 bits, MSB comes from core_bit
    logic [2:0] bit_cnt;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            byte_shift  <= 7'h00;
            bit_cnt     <= 3'd0;
            random_byte <= 8'h00;
            byte_valid  <= 1'b0;
        end else if (core_valid) begin
            byte_shift <= {byte_shift[5:0], core_bit};
            if (bit_cnt == 3'd7) begin
                bit_cnt     <= 3'd0;
                random_byte <= {byte_shift, core_bit};
                byte_valid  <= 1'b1;
            end else begin
                bit_cnt    <= bit_cnt + 1'b1;
                byte_valid <= 1'b0;
            end
        end else begin
            byte_valid <= 1'b0;
        end
    end

    // --- Bit counter ---
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            bits_generated <= 32'd0;
        else if (core_valid)
            bits_generated <= bits_generated + 1'b1;
    end

endmodule
