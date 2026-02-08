SIM ?= verilator
TOPLEVEL_LANG ?= verilog
TOPLEVEL = trng_top
MODULE = test_trng

VERILOG_SOURCES = $(PWD)/../rtl/ring_oscillator.sv \
                  $(PWD)/../rtl/trng_core.sv \
                  $(PWD)/../rtl/trng_top.sv

EXTRA_ARGS += --timing -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC -Wno-fatal

export TRNG_NUM_BITS ?= 5000

include $(shell python3 -m cocotb_tools.config --makefiles)/Makefile.sim
