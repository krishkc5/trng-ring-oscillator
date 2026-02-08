# True Random Number Generator (TRNG) using Ring Oscillators

A hardware-software co-simulation project implementing a TRNG based on ring oscillators, with SystemVerilog RTL and Python-driven simulation/analysis using Verilator. Targets the **ULX3S** FPGA board (Lattice ECP5).

## Project Overview

This project implements a True Random Number Generator using the jitter and metastability inherent in ring oscillators. Multiple ring oscillators with slightly different frequencies are XORed together to harvest entropy, producing high-quality random bits.

### Key Features

- **Hardware TRNG**: SystemVerilog implementation with 8 ring oscillators (3-11 inverters each)
- **Python Simulation**: Verilator + pyverilator for RTL compilation and simulation
- **Statistical Analysis**: Comprehensive randomness testing and visualization
- **FPGA Demo**: ULX3S board support with LED display and UART output

## Files

```
trng_project/
├── rtl/
│   ├── ring_oscillator.sv   # configurable ring oscillator
│   ├── trng_core.sv         # entropy extraction (XOR + sync chain + sampler)
│   ├── trng_top.sv          # top-level wrapper (warmup, byte accumulator)
│   └── trng_demo.sv         # ULX3S demo (buttons, LEDs, UART TX)
├── scripts/
│   └── capture_serial.py    # capture TRNG bytes from FPGA over serial
├── tb/
│   └── test_trng.py         # cocotb testbench
├── run_trng.py              # Verilator simulation driver
├── analysis.py              # randomness analysis & plotting
├── utils.py                 # NIST tests, entropy extractors
├── ulx3s_v20.lpf            # ULX3S pin constraints
├── Makefile                 # build, program, simulate
└── README.md
```

## Setup

### Simulation tools

```bash
brew install verilator
pip3 install pyverilator numpy matplotlib scipy pandas
```

### FPGA toolchain (for ULX3S deployment)

```bash
brew install yosys nextpnr trellis openFPGALoader
```

If `brew install nextpnr` doesn't include the ECP5 backend, install from source or use:

```bash
brew install --HEAD YosysHQ/oss-cad-suite/nextpnr-ecp5
```

## Simulation

Run the TRNG simulation (Verilator C++ testbench):

```bash
make sim       # build + run 100k bits
make analyze   # run randomness analysis on output
make lint      # lint all RTL
make cocotb    # run cocotb testbench
```

## FPGA Demo (ULX3S)

### Building the bitstream

```bash
make demo
```

This runs yosys (synthesis) -> nextpnr-ecp5 (place & route) -> ecppack (bitstream).
The output bitstream is at `fpga_build/trng_demo.bit`.

If your board is not the 85F variant, specify the device:

```bash
make demo DEVICE=12k   # for LFE5U-12F
make demo DEVICE=25k   # for LFE5U-25F
make demo DEVICE=45k   # for LFE5U-45F
```

### Programming the FPGA

Connect the ULX3S to your Mac via the **US1** micro-USB connector (not US2!).

Verify the board is recognized:

```bash
ls /dev/cu.usbserial-*
```

Program:

```bash
make program
```

This uses openFPGALoader. On Windows, use fujprog instead:

```
fujprog.exe fpga_build\trng_demo.bit
```

### Using the demo

| Button        | Function                    |
| ------------- | --------------------------- |
| btn[0] (PWR)  | Reset                       |
| btn[1] (UP)   | Toggle TRNG enable          |
| btn[2] (DOWN) | Freeze/unfreeze LED display |

- **LEDs off / alternating pattern**: TRNG disabled. Press UP to enable.
- **LEDs flickering randomly**: TRNG active, displaying random bytes.
- **LEDs frozen**: Press DOWN again to unfreeze.

### Capturing random data from the FPGA

The demo also transmits random bytes over UART (115200 baud, 8N1) via the FTDI chip on US1.

```bash
pip3 install pyserial

# Auto-detect port, capture 10000 bytes:
python3 scripts/capture_serial.py

# Specify port and byte count:
python3 scripts/capture_serial.py -p /dev/cu.usbserial-120001 -n 100000

# Analyze the captured data:
python3 analysis.py --input sim/fpga_random_bits.npy
```

## How the hardware works

Each ring oscillator is an odd number of NOT gates connected in a loop. They oscillate because of propagation delay. We use 8 oscillators with different inverter counts (3, 5, 7, 9, 11, 5, 7, 9) running at slightly different frequencies.

The randomness comes from:

- Timing jitter in the oscillators
- Metastability when sampling
- Phase differences between oscillators

All oscillator outputs get XORed together, passed through a 2-stage synchronization chain, and sampled at a divided clock rate to produce random bits.

## Test results

If it's working properly:

- ~50% ones and zeros
- No obvious patterns in autocorrelation
- Shannon entropy close to 1.0
- Passes basic NIST tests

The analysis script will tell show if something looks wrong.

## Common issues

- **No serial device found**: Make sure you're using the US1 connector, not US2.
- **Compilation errors**: Ensure yosys, nextpnr-ecp5, and ecppack are in your PATH.
- **Poor randomness**: Try increasing WARMUP_CYCLES or SAMPLE_DIVIDER (default 32) in trng_demo.sv.
- **LEDs not changing**: Press btn[1] (UP) to enable the TRNG.
