// ring_oscillator.sv
// Ring oscillator with configurable inverter count.
//
// FPGA: The feedback loop creates real oscillation from propagation delay.
//       Use (* keep *) / (* dont_touch *) to prevent synthesis optimization.
//
// Simulation (VERILATOR): The inject_bit input allows the testbench to
//             drive the output directly, emulating jittery oscillation.

/* verilator lint_off UNUSEDPARAM */
module ring_oscillator #(
    parameter NUM_INVERTERS = 5   // must be odd for oscillation
) (
    input  logic enable,
    input  logic inject_bit,   // testbench jitter injection (sim only)
    output logic osc_out
);

`ifndef VERILATOR
    // === Synthesis / FPGA path ===
    (* keep *) logic [NUM_INVERTERS-1:0] chain;

    assign chain[0] = enable ? ~chain[NUM_INVERTERS-1] : 1'b0;

    genvar i;
    generate
        for (i = 1; i < NUM_INVERTERS; i++) begin : inv
            assign chain[i] = ~chain[i-1];
        end
    endgenerate

    assign osc_out = chain[NUM_INVERTERS-1];
`else
    // === Verilator simulation path ===
    // Testbench drives inject_bit with randomized toggling to model jitter.
    assign osc_out = enable ? inject_bit : 1'b0;
`endif

endmodule
