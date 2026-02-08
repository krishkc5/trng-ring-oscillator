// trng_demo.sv
// ULX3S FPGA demo for the TRNG project.
//
// Maps TRNG outputs to LEDs and uses buttons for control:
//   btn[1] (UP)    = enable TRNG
//   btn[2] (DOWN)  = freeze current byte on LEDs
//   led[7:0]       = current random byte output
//
// When enabled, LEDs continuously display the latest random byte.
// Press btn[2] to freeze/unfreeze the display.
// FTDI UART TX outputs random bytes at 115200 baud for PC capture.

module trng_demo (
    input  logic        clk_25mhz,
    /* verilator lint_off UNUSEDSIGNAL */
    input  logic [6:0]  btn,
    /* verilator lint_on UNUSEDSIGNAL */
    output logic [7:0]  led,

    // UART output to PC via FTDI
    output logic        ftdi_rxd   // FPGA TX -> FTDI RX -> PC
);

    // --- Reset generation from btn[0] (active-high on ULX3S, directly usable) ---
    // btn[0] active-high power/user button. Use as reset.
    // Synchronize and create active-low reset.
    logic rst_sync1, rst_sync2;
    logic rst_n;

    always_ff @(posedge clk_25mhz) begin
        rst_sync1 <= btn[0];
        rst_sync2 <= rst_sync1;
    end
    assign rst_n = ~rst_sync2;

    // --- Button synchronization ---
    logic btn1_sync1, btn1_sync2;  // enable
    logic btn2_sync1, btn2_sync2;  // freeze

    always_ff @(posedge clk_25mhz) begin
        btn1_sync1 <= btn[1];
        btn1_sync2 <= btn1_sync1;
        btn2_sync1 <= btn[2];
        btn2_sync2 <= btn2_sync1;
    end

    // --- Edge detect for freeze toggle ---
    logic btn2_prev;
    logic freeze;

    always_ff @(posedge clk_25mhz or negedge rst_n) begin
        if (!rst_n) begin
            btn2_prev <= 1'b0;
            freeze    <= 1'b0;
        end else begin
            btn2_prev <= btn2_sync2;
            if (btn2_sync2 && !btn2_prev)
                freeze <= ~freeze;
        end
    end

    // --- TRNG enable: toggle with btn[1] ---
    logic btn1_prev;
    logic trng_enable;

    always_ff @(posedge clk_25mhz or negedge rst_n) begin
        if (!rst_n) begin
            btn1_prev   <= 1'b0;
            trng_enable <= 1'b0;
        end else begin
            btn1_prev <= btn1_sync2;
            if (btn1_sync2 && !btn1_prev)
                trng_enable <= ~trng_enable;
        end
    end

    // --- TRNG core ---
    /* verilator lint_off UNUSEDSIGNAL */
    logic        random_bit, bit_valid;
    logic [7:0]  random_byte;
    logic        byte_valid;
    logic [31:0] bits_generated;
    logic        active;
    /* verilator lint_on UNUSEDSIGNAL */

    trng_top #(
        .NUM_OSCILLATORS (8),
        .SAMPLE_DIVIDER  (32),
        .WARMUP_CYCLES   (65536)  // ~2.6ms at 25MHz, proper warmup for real HW
    ) u_trng (
        .clk            (clk_25mhz),
        .rst_n          (rst_n),
        .enable         (trng_enable),
        .osc_inject     (8'd0),       // unused on FPGA (synthesis path used)
        .random_bit     (random_bit),
        .bit_valid      (bit_valid),
        .random_byte    (random_byte),
        .byte_valid     (byte_valid),
        .bits_generated (bits_generated),
        .active         (active)
    );

    // --- LED display ---
    // Show random byte on LEDs, freeze when btn[2] toggled.
    logic [7:0] led_reg;

    always_ff @(posedge clk_25mhz or negedge rst_n) begin
        if (!rst_n)
            led_reg <= 8'h00;
        else if (!freeze && byte_valid)
            led_reg <= random_byte;
    end

    assign led = trng_enable ? led_reg : 8'b10101010;  // pattern when disabled

    // --- UART transmitter (115200 baud @ 25MHz) ---
    // Sends each random byte out over FTDI for PC-side analysis.
    localparam BAUD_DIV = 217;  // 25_000_000 / 115_200 ~ 217

    // 8N1 UART TX state machine
    // States: 0=idle, 1=start, 2..9=D0..D7, 10=stop
    logic [7:0]  uart_shift;
    logic [3:0]  uart_state;
    logic [7:0]  uart_baud_cnt;
    logic        uart_busy;
    logic        uart_tx_reg;

    // Latch byte when available and not busy
    logic [7:0]  uart_data;
    logic        uart_start;

    always_ff @(posedge clk_25mhz or negedge rst_n) begin
        if (!rst_n) begin
            uart_start <= 1'b0;
            uart_data  <= 8'h00;
        end else if (byte_valid && !uart_busy) begin
            uart_data  <= random_byte;
            uart_start <= 1'b1;
        end else begin
            uart_start <= 1'b0;
        end
    end

    always_ff @(posedge clk_25mhz or negedge rst_n) begin
        if (!rst_n) begin
            uart_shift    <= 8'hFF;
            uart_state    <= 4'd0;
            uart_baud_cnt <= 8'd0;
            uart_busy     <= 1'b0;
            uart_tx_reg   <= 1'b1;  // idle high
        end else if (!uart_busy && uart_start) begin
            uart_shift    <= uart_data;
            uart_state    <= 4'd1;      // enter start-bit state
            uart_baud_cnt <= 8'd0;
            uart_busy     <= 1'b1;
            uart_tx_reg   <= 1'b0;      // start bit = low
        end else if (uart_busy) begin
            if (uart_baud_cnt == BAUD_DIV - 1) begin
                uart_baud_cnt <= 8'd0;
                uart_state    <= uart_state + 1;
                case (uart_state)
                    4'd1, 4'd2, 4'd3, 4'd4,
                    4'd5, 4'd6, 4'd7, 4'd8: begin
                        // Output next data bit (LSB first)
                        uart_tx_reg <= uart_shift[0];
                        uart_shift  <= {1'b0, uart_shift[7:1]};
                    end
                    4'd9: begin
                        // All 8 data bits sent, output stop bit
                        uart_tx_reg <= 1'b1;
                    end
                    4'd10: begin
                        // Stop bit done, return to idle
                        uart_state <= 4'd0;
                        uart_busy  <= 1'b0;
                        uart_tx_reg <= 1'b1;
                    end
                    default: begin
                        uart_state <= 4'd0;
                        uart_busy  <= 1'b0;
                        uart_tx_reg <= 1'b1;
                    end
                endcase
            end else begin
                uart_baud_cnt <= uart_baud_cnt + 1;
            end
        end
    end

    assign ftdi_rxd = uart_tx_reg;

endmodule
