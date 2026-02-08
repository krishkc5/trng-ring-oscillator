// trng_core.sv
// Entropy core: 8 ring oscillators -> XOR -> sync chain -> sampled output.
//
// The oscillators use varied inverter counts (3,5,7,9,11,5,7,9) producing
// different propagation delays for maximum phase variation.

module trng_core #(
    parameter NUM_OSCILLATORS = 8,
    parameter SAMPLE_DIVIDER  = 32   // sample every N clocks
) (
    input  logic                       clk,
    input  logic                       rst_n,
    input  logic                       enable,
    input  logic [NUM_OSCILLATORS-1:0] osc_inject,  // jitter injection (sim)
    output logic                       random_bit,
    output logic                       valid
);

    // --- Oscillator bank with varied inverter counts ---
    logic [NUM_OSCILLATORS-1:0] osc_outputs;

    // Instantiate each oscillator with a different inverter count
    // for maximum frequency diversity.
    generate
        // osc 0: 3 inverters
        if (NUM_OSCILLATORS > 0) begin : osc0
            ring_oscillator #(.NUM_INVERTERS(3)) u_osc (
                .enable(enable), .inject_bit(osc_inject[0]), .osc_out(osc_outputs[0]));
        end
        // osc 1: 5 inverters
        if (NUM_OSCILLATORS > 1) begin : osc1
            ring_oscillator #(.NUM_INVERTERS(5)) u_osc (
                .enable(enable), .inject_bit(osc_inject[1]), .osc_out(osc_outputs[1]));
        end
        // osc 2: 7 inverters
        if (NUM_OSCILLATORS > 2) begin : osc2
            ring_oscillator #(.NUM_INVERTERS(7)) u_osc (
                .enable(enable), .inject_bit(osc_inject[2]), .osc_out(osc_outputs[2]));
        end
        // osc 3: 9 inverters
        if (NUM_OSCILLATORS > 3) begin : osc3
            ring_oscillator #(.NUM_INVERTERS(9)) u_osc (
                .enable(enable), .inject_bit(osc_inject[3]), .osc_out(osc_outputs[3]));
        end
        // osc 4: 11 inverters
        if (NUM_OSCILLATORS > 4) begin : osc4
            ring_oscillator #(.NUM_INVERTERS(11)) u_osc (
                .enable(enable), .inject_bit(osc_inject[4]), .osc_out(osc_outputs[4]));
        end
        // osc 5: 5 inverters
        if (NUM_OSCILLATORS > 5) begin : osc5
            ring_oscillator #(.NUM_INVERTERS(5)) u_osc (
                .enable(enable), .inject_bit(osc_inject[5]), .osc_out(osc_outputs[5]));
        end
        // osc 6: 7 inverters
        if (NUM_OSCILLATORS > 6) begin : osc6
            ring_oscillator #(.NUM_INVERTERS(7)) u_osc (
                .enable(enable), .inject_bit(osc_inject[6]), .osc_out(osc_outputs[6]));
        end
        // osc 7: 9 inverters
        if (NUM_OSCILLATORS > 7) begin : osc7
            ring_oscillator #(.NUM_INVERTERS(9)) u_osc (
                .enable(enable), .inject_bit(osc_inject[7]), .osc_out(osc_outputs[7]));
        end
    endgenerate

    // --- Entropy extraction: XOR all oscillator outputs ---
    logic entropy_xor;
    assign entropy_xor = ^osc_outputs;

    // --- Synchronization chain (metastability mitigation) ---
    logic sync_ff1, sync_ff2;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sync_ff1 <= 1'b0;
            sync_ff2 <= 1'b0;
        end else begin
            sync_ff1 <= entropy_xor;
            sync_ff2 <= sync_ff1;
        end
    end

    // --- Sampling divider ---
    localparam CNT_W = $clog2(SAMPLE_DIVIDER);
    logic [CNT_W-1:0] sample_cnt;
    logic sample_tick;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sample_cnt  <= {CNT_W{1'b0}};
            sample_tick <= 1'b0;
        end else if (enable) begin
            if (sample_cnt == (SAMPLE_DIVIDER - 1)) begin
                sample_cnt  <= {CNT_W{1'b0}};
                sample_tick <= 1'b1;
            end else begin
                sample_cnt  <= sample_cnt + 1'b1;
                sample_tick <= 1'b0;
            end
        end else begin
            sample_cnt  <= {CNT_W{1'b0}};
            sample_tick <= 1'b0;
        end
    end

    // --- Output register ---
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            random_bit <= 1'b0;
            valid      <= 1'b0;
        end else if (sample_tick && enable) begin
            random_bit <= sync_ff2;
            valid      <= 1'b1;
        end else begin
            valid <= 1'b0;
        end
    end

endmodule
