# Makefile for TRNG project — ULX3S (Lattice ECP5)
# Open-source toolchain: yosys + nextpnr-ecp5 + ecppack + openFPGALoader
#
# Usage:
#   make demo       — synthesize + place-and-route → bitstream
#   make program    — program FPGA via openFPGALoader
#   make sim        — build and run Verilator simulation
#   make analyze    — run randomness analysis on sim output
#   make cocotb     — run cocotb testbench
#   make clean      — remove build artifacts

# ---------- Board config (change DEVICE if you have 12F/25F/45F) ----------
DEVICE   ?= 85k
PACKAGE  ?= CABGA381
LPF      ?= ulx3s_v20.lpf

# ---------- Toolchain --------------------------------------------------
PYTHON   ?= python3
YOSYS    ?= yosys
NEXTPNR  ?= nextpnr-ecp5
ECPPACK  ?= ecppack
LOADER   ?= openFPGALoader

# ---------- Sources -----------------------------------------------------
TOP      = trng_demo
RTL_DIR  = rtl
RTL      = $(RTL_DIR)/ring_oscillator.sv \
           $(RTL_DIR)/trng_core.sv       \
           $(RTL_DIR)/trng_top.sv        \
           $(RTL_DIR)/trng_demo.sv

# Core RTL only (no demo wrapper) for simulation
RTL_SIM  = $(RTL_DIR)/ring_oscillator.sv \
           $(RTL_DIR)/trng_core.sv       \
           $(RTL_DIR)/trng_top.sv

# ---------- Build dirs --------------------------------------------------
BUILD    = fpga_build
SIM_DIR  = sim
OBJ_DIR  = obj_dir
JSON     = $(BUILD)/$(TOP).json
CONFIG   = $(BUILD)/$(TOP).config
BIT      = $(BUILD)/$(TOP).bit
SIM_BIN  = $(OBJ_DIR)/sim_trng

# =======================================================================

.PHONY: demo program sim analyze cocotb lint clean

# --- FPGA bitstream ----------------------------------------------------
demo: $(BIT)
	@echo ""
	@echo "Bitstream ready: $(BIT)"
	@echo "Run 'make program' to load it onto the ULX3S."

$(BUILD):
	mkdir -p $(BUILD)

$(JSON): $(RTL) | $(BUILD)
	$(YOSYS) -p "read_verilog -sv $(RTL); synth_ecp5 -top $(TOP) -json $@"

$(CONFIG): $(JSON) $(LPF)
	$(NEXTPNR) --$(DEVICE) --json $(JSON) --lpf $(LPF) \
	           --package $(PACKAGE) --textcfg $@

$(BIT): $(CONFIG)
	$(ECPPACK) --compress --input $< --bit $@

program: $(BIT)
	$(LOADER) --board=ulx3s $<

# --- Verilator simulation ----------------------------------------------
$(SIM_BIN): $(RTL_SIM) tb/sim_trng.cpp
	verilator --cc --exe -sv --build -j 4 \
	  -Wall -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC -Wno-fatal \
	  --Mdir $(OBJ_DIR) --top-module trng_top \
	  $(RTL_SIM) tb/sim_trng.cpp -o sim_trng

sim: $(SIM_BIN)
	@mkdir -p $(SIM_DIR)
	$(SIM_BIN) --num_bits 100000 --warmup 5000 --output $(SIM_DIR)/random_bits.bin
	@echo ""
	@echo "Converting to numpy..."
	@$(PYTHON) -c "import numpy as np; \
	  bits = np.loadtxt('$(SIM_DIR)/random_bits.bin.txt', dtype=np.uint8); \
	  np.save('$(SIM_DIR)/random_bits.npy', bits); \
	  print(f'  {len(bits)} bits saved to $(SIM_DIR)/random_bits.npy')"

# --- Analysis -----------------------------------------------------------
analyze: $(SIM_DIR)/random_bits.npy
	MPLBACKEND=Agg $(PYTHON) analysis.py --input $(SIM_DIR)/random_bits.npy

# --- cocotb testbench ---------------------------------------------------
cocotb:
	cd tb && make SIM=verilator

# --- Lint ---------------------------------------------------------------
lint:
	verilator --lint-only -sv $(RTL_SIM) --top-module trng_top \
	  -Wall -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC
	verilator --lint-only -sv $(RTL) --top-module trng_demo \
	  -Wall -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC

# --- Clean --------------------------------------------------------------
clean:
	rm -rf $(BUILD) $(OBJ_DIR) $(SIM_DIR) sim_build plots \
	       tb/sim_build tb/results.xml tb/sim_output \
	       __pycache__ tb/__pycache__
