// sim_trng.cpp — Verilator testbench for trng_top
//
// Models ring oscillator jitter realistically: each oscillator has a
// free-running phase that accumulates Gaussian timing jitter every cycle.
// The oscillator output toggles when its phase wraps past a half-period.
// This produces correlated-within-oscillator, independent-across-oscillator
// bit streams whose XOR has genuine entropy from phase noise.

#include <verilated.h>
#include "Vtrng_top.h"

#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <ctime>
#include <vector>
#include <random>

static vluint64_t sim_time = 0;
double sc_time_stamp() { return sim_time; }

// Simulated ring oscillator with jitter
struct SimOscillator {
    double phase;           // accumulated phase (wraps at 1.0)
    double nominal_freq;    // cycles per system clock tick
    double jitter_sigma;    // std dev of frequency jitter (fraction of nominal)
    int    output;          // current output bit

    SimOscillator(double freq, double jitter)
        : phase(0.0), nominal_freq(freq), jitter_sigma(jitter), output(0) {}

    void step(std::mt19937& rng) {
        // Add Gaussian jitter to the frequency each cycle
        std::normal_distribution<double> jitter_dist(nominal_freq, jitter_sigma);
        double freq = jitter_dist(rng);
        if (freq < 0) freq = 0;
        phase += freq;
        // Toggle output on each half-period crossing
        if (phase >= 1.0) {
            phase -= 1.0;
            output ^= 1;
        }
    }
};

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);

    int num_bits  = 100000;
    int warmup    = 5000;
    const char* outfile = "sim/random_bits.bin";
    unsigned seed = 42;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--num_bits") == 0 && i+1 < argc)
            num_bits = atoi(argv[++i]);
        else if (strcmp(argv[i], "--warmup") == 0 && i+1 < argc)
            warmup = atoi(argv[++i]);
        else if (strcmp(argv[i], "--output") == 0 && i+1 < argc)
            outfile = argv[++i];
        else if (strcmp(argv[i], "--seed") == 0 && i+1 < argc)
            seed = (unsigned)atoi(argv[++i]);
    }

    printf("TRNG Verilator Simulation\n");
    printf("  num_bits: %d\n", num_bits);
    printf("  warmup:   %d cycles\n", warmup);
    printf("  seed:     %u\n", seed);
    printf("  output:   %s\n\n", outfile);

    Vtrng_top* dut = new Vtrng_top;
    std::mt19937 rng(seed);

    // Model 8 ring oscillators with realistic parameters.
    // Inverter counts [3,5,7,9,11,5,7,9] map to frequencies relative to
    // the system clock. With a 25 MHz system clock, a 3-inverter RO runs
    // at ~800 MHz (freq ratio ~32), 11-inverter at ~200 MHz (ratio ~8).
    //
    // Jitter model: each inverter stage has ~3-5ps of timing jitter.
    // Over N oscillations per system clock, jitter accumulates as sqrt(N).
    // A 3-inv RO at ~800MHz does ~32 oscillations per 25MHz clock tick.
    // Per-oscillation jitter: ~5% of period.  Accumulated: sqrt(32)*5% ~ 28%.
    // We model this as the sigma of a Gaussian on the frequency per tick.
    SimOscillator oscs[] = {
        {32.0 / 25.0, 0.35},   // 3 inv, ~800MHz, sqrt(32)*0.06
        {20.0 / 25.0, 0.22},   // 5 inv, ~500MHz, sqrt(20)*0.05
        {14.0 / 25.0, 0.17},   // 7 inv, ~350MHz, sqrt(14)*0.045
        {11.0 / 25.0, 0.13},   // 9 inv, ~275MHz, sqrt(11)*0.04
        { 8.5 / 25.0, 0.10},   // 11 inv, ~213MHz, sqrt(8.5)*0.035
        {19.5 / 25.0, 0.21},   // 5 inv, slightly different
        {13.7 / 25.0, 0.16},   // 7 inv, slightly different
        {10.8 / 25.0, 0.12},   // 9 inv, slightly different
    };

    // Randomize initial phases so oscillators don't start in lockstep
    std::uniform_real_distribution<double> phase_dist(0.0, 1.0);
    for (auto& osc : oscs) {
        osc.phase = phase_dist(rng);
        osc.output = (rng() & 1);
    }

    auto inject_jitter = [&]() -> uint8_t {
        uint8_t val = 0;
        for (int i = 0; i < 8; i++) {
            oscs[i].step(rng);
            val |= (oscs[i].output << i);
        }
        return val;
    };

    auto tick = [&]() {
        dut->osc_inject = inject_jitter();
        dut->clk = 1;
        dut->eval();
        sim_time++;
        dut->clk = 0;
        dut->eval();
        sim_time++;
    };

    // --- Reset ---
    printf("Resetting...\n");
    dut->rst_n = 0;
    dut->enable = 0;
    dut->osc_inject = 0;
    dut->clk = 0;
    dut->eval();
    for (int i = 0; i < 20; i++) tick();
    dut->rst_n = 1;
    for (int i = 0; i < 10; i++) tick();

    // --- Enable and warmup ---
    printf("Warming up (%d cycles)...\n", warmup);
    dut->enable = 1;
    for (int i = 0; i < warmup; i++) tick();
    printf("  warmup complete, active=%d\n", (int)dut->active);

    if (!dut->active) {
        printf("WARNING: TRNG not active after warmup\n");
    }

    // --- Collect random bits ---
    printf("Collecting %d random bits...\n", num_bits);
    std::vector<uint8_t> bits;
    bits.reserve(num_bits);

    int cycles = 0;
    time_t start = time(NULL);

    while ((int)bits.size() < num_bits) {
        tick();
        cycles++;

        if (dut->bit_valid) {
            bits.push_back(dut->random_bit & 1);
        }

        if (bits.size() % 10000 == 0 && bits.size() > 0 && dut->bit_valid) {
            printf("  %zu/%d bits\r", bits.size(), num_bits);
            fflush(stdout);
        }

        if (cycles > num_bits * 200) {
            printf("\nTimeout after %d cycles with %zu bits\n", cycles, bits.size());
            break;
        }
    }

    time_t elapsed = time(NULL) - start;
    printf("  Collected %zu bits in %ld seconds (%d cycles, %.1f cycles/bit)\n",
           bits.size(), elapsed, cycles,
           bits.size() > 0 ? (double)cycles / bits.size() : 0.0);

    // --- Quick statistics ---
    int ones = 0;
    for (auto b : bits) ones += b;
    int zeros = (int)bits.size() - ones;
    double ratio = (double)ones / bits.size();
    printf("\nQuick stats:\n");
    printf("  ones:  %d (%.2f%%)\n", ones, 100.0 * ones / bits.size());
    printf("  zeros: %d (%.2f%%)\n", zeros, 100.0 * zeros / bits.size());
    printf("  ratio: %.4f %s\n", ratio,
           (ratio > 0.4 && ratio < 0.6) ? "(OK)" : "(WARNING: biased)");
    printf("  HW counter: %u\n", dut->bits_generated);

    // --- Save packed binary ---
    int num_bytes = ((int)bits.size() + 7) / 8;
    std::vector<uint8_t> packed(num_bytes, 0);
    for (size_t i = 0; i < bits.size(); i++) {
        if (bits[i])
            packed[i / 8] |= (1 << (7 - (i % 8)));
    }

    FILE* fp = fopen(outfile, "wb");
    if (fp) {
        fwrite(packed.data(), 1, packed.size(), fp);
        fclose(fp);
        printf("\nSaved %d packed bytes to %s\n", num_bytes, outfile);
    } else {
        printf("\nERROR: Could not open %s\n", outfile);
    }

    // --- Save text (one bit per line) for Python ---
    char txtfile[512];
    snprintf(txtfile, sizeof(txtfile), "%s.txt", outfile);
    fp = fopen(txtfile, "w");
    if (fp) {
        for (auto b : bits) fprintf(fp, "%d\n", b);
        fclose(fp);
        printf("Saved bit-per-line to %s\n", txtfile);
    }

    dut->final();
    delete dut;
    printf("\nDone!\n");
    return 0;
}
