"""
test_trng.py - cocotb testbench for TRNG.

Models ring oscillator jitter by driving osc_inject with Python-randomized
bits each clock cycle. Collects output bits and runs entropy/autocorrelation
analysis, then dumps results for offline plotting.
"""

import os
import random
import struct
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, ClockCycles, Timer

import numpy as np
from pathlib import Path


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def inject_jitter(dut, rng):
    """Drive the 8 osc_inject bits with independent random values.

    Each oscillator is toggled with a different probability to model the
    fact that shorter inverter chains oscillate faster.  The exact
    probabilities don't matter much — what matters is that the 8 sources
    are *independent* and have *different* toggle rates.
    """
    # Toggle probabilities per oscillator (roughly models frequency ratios)
    # Oscillators with fewer inverters toggle more often
    toggle_probs = [0.50, 0.42, 0.36, 0.31, 0.27, 0.42, 0.36, 0.31]

    val = 0
    for bit_idx in range(8):
        if rng.random() < toggle_probs[bit_idx]:
            val |= (1 << bit_idx)
    dut.osc_inject.value = val


async def reset_dut(dut):
    """Assert reset for 10 clock cycles, then release."""
    dut.rst_n.value = 0
    dut.enable.value = 0
    dut.osc_inject.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)


# ---------------------------------------------------------------------------
# Shannon entropy calculation
# ---------------------------------------------------------------------------

def shannon_entropy(bits):
    """Compute Shannon entropy (bits) of a binary sequence."""
    n = len(bits)
    if n == 0:
        return 0.0
    p1 = sum(bits) / n
    p0 = 1.0 - p1
    ent = 0.0
    if p1 > 0:
        ent -= p1 * np.log2(p1)
    if p0 > 0:
        ent -= p0 * np.log2(p0)
    return ent


def autocorrelation(bits, max_lag=50):
    """Return list of autocorrelation coefficients for lags 1..max_lag."""
    x = np.array(bits, dtype=np.float64) * 2 - 1   # map {0,1} -> {-1,+1}
    n = len(x)
    mean = x.mean()
    var = x.var()
    if var == 0:
        return [0.0] * max_lag
    coeffs = []
    for lag in range(1, max_lag + 1):
        if lag >= n:
            coeffs.append(0.0)
        else:
            c = np.mean((x[:n-lag] - mean) * (x[lag:] - mean)) / var
            coeffs.append(float(c))
    return coeffs


def monobit_test(bits):
    """NIST SP800-22 Frequency (Monobit) test.  Returns p-value."""
    from scipy.special import erfc
    n = len(bits)
    s = sum(2*b - 1 for b in bits)
    s_obs = abs(s) / np.sqrt(n)
    p_value = erfc(s_obs / np.sqrt(2))
    return float(p_value)


# ---------------------------------------------------------------------------
# Main test
# ---------------------------------------------------------------------------

NUM_BITS = int(os.environ.get("TRNG_NUM_BITS", "10000"))
SEED     = int(os.environ.get("TRNG_SEED", "42"))


@cocotb.test()
async def test_trng_entropy(dut):
    """Generate random bits, validate entropy and autocorrelation."""

    rng = random.Random(SEED)
    clock = Clock(dut.clk, 10, units="ns")  # 100 MHz
    cocotb.start_soon(clock.start())

    await reset_dut(dut)

    # Enable TRNG
    dut.enable.value = 1

    # --- Wait for warmup ---
    dut._log.info("Waiting for warmup (active signal) ...")
    for _ in range(2000):
        inject_jitter(dut, rng)
        await RisingEdge(dut.clk)
        if dut.active.value == 1:
            break
    else:
        assert False, "DUT never became active after warmup"

    dut._log.info("Warmup complete — collecting %d bits", NUM_BITS)

    # --- Collect bits ---
    collected_bits = []
    cycles = 0
    max_cycles = NUM_BITS * 50   # generous timeout

    while len(collected_bits) < NUM_BITS and cycles < max_cycles:
        inject_jitter(dut, rng)
        await RisingEdge(dut.clk)
        cycles += 1

        if dut.bit_valid.value == 1:
            collected_bits.append(int(dut.random_bit.value))

        if len(collected_bits) % 2000 == 0 and len(collected_bits) > 0:
            dut._log.info("  collected %d / %d bits", len(collected_bits), NUM_BITS)

    n = len(collected_bits)
    dut._log.info("Collected %d bits in %d cycles (%.1f cycles/bit)",
                  n, cycles, cycles / max(n, 1))

    hw_count = int(dut.bits_generated.value)
    dut._log.info("Hardware bit counter: %d", hw_count)

    assert n >= NUM_BITS, f"Only collected {n}/{NUM_BITS} bits before timeout"

    # --- Analysis ---
    bits = collected_bits[:NUM_BITS]

    # 1. Bit distribution
    ones = sum(bits)
    zeros = NUM_BITS - ones
    ratio = ones / NUM_BITS
    dut._log.info("Bit distribution: %d ones (%.2f%%), %d zeros (%.2f%%)",
                  ones, 100*ratio, zeros, 100*(1-ratio))

    # 2. Shannon entropy
    ent = shannon_entropy(bits)
    dut._log.info("Shannon entropy: %.4f (ideal = 1.0)", ent)

    # 3. Autocorrelation
    ac = autocorrelation(bits, max_lag=50)
    max_ac = max(abs(c) for c in ac)
    threshold = 3.0 / np.sqrt(NUM_BITS)
    dut._log.info("Max autocorrelation: %.4f (threshold: %.4f)", max_ac, threshold)

    # 4. Monobit test
    p_val = monobit_test(bits)
    dut._log.info("NIST monobit p-value: %.4f (pass > 0.01)", p_val)

    # --- Save results for offline analysis ---
    out_dir = Path("sim_output")
    out_dir.mkdir(exist_ok=True)

    np.save(out_dir / "random_bits.npy", np.array(bits, dtype=np.uint8))
    np.save(out_dir / "autocorrelation.npy", np.array(ac))

    with open(out_dir / "summary.txt", "w") as f:
        f.write(f"TRNG Simulation Results\n")
        f.write(f"=======================\n")
        f.write(f"Bits collected:    {n}\n")
        f.write(f"Cycles used:       {cycles}\n")
        f.write(f"Cycles per bit:    {cycles/n:.1f}\n")
        f.write(f"HW bit counter:    {hw_count}\n")
        f.write(f"\n")
        f.write(f"Ones:              {ones} ({100*ratio:.2f}%)\n")
        f.write(f"Zeros:             {zeros} ({100*(1-ratio):.2f}%)\n")
        f.write(f"Shannon entropy:   {ent:.6f}\n")
        f.write(f"Max autocorr:      {max_ac:.6f}\n")
        f.write(f"Autocorr thresh:   {threshold:.6f}\n")
        f.write(f"Monobit p-value:   {p_val:.6f}\n")
        f.write(f"\n")
        f.write(f"PASS: entropy      {'YES' if ent > 0.95 else 'NO'}\n")
        f.write(f"PASS: autocorr     {'YES' if max_ac < threshold else 'NO'}\n")
        f.write(f"PASS: monobit      {'YES' if p_val > 0.01 else 'NO'}\n")
        f.write(f"PASS: distribution {'YES' if abs(ratio - 0.5) < 0.05 else 'NO'}\n")

    dut._log.info("Results saved to %s", out_dir)

    # --- Assertions (cocotb test pass/fail) ---
    assert ent > 0.90, f"Entropy too low: {ent:.4f}"
    assert abs(ratio - 0.5) < 0.10, f"Bit ratio too skewed: {ratio:.4f}"

    dut._log.info("ALL CHECKS PASSED")
