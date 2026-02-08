#!/usr/bin/env python3
"""
analysis.py - check if the TRNG output is actually random
"""

import os
import sys
import argparse
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats
from pathlib import Path

class TRNGAnalyzer:
    def __init__(self, bits):
        self.bits = np.array(bits, dtype=np.uint8)
        self.n = len(self.bits)
        self.results = {}
        
    def bit_distribution_test(self):
        # count 0s and 1s
        n_ones = np.sum(self.bits)
        n_zeros = self.n - n_ones
        
        expected = self.n / 2
        
        # chi squared
        chi_squared = ((n_ones - expected)**2 + (n_zeros - expected)**2) / expected
        p_value = 1 - stats.chi2.cdf(chi_squared, df=1)
        
        self.results['bit_distribution'] = {
            'n_zeros': n_zeros,
            'n_ones': n_ones,
            'ratio_ones': n_ones / self.n,
            'chi_squared': chi_squared,
            'p_value': p_value,
            'pass': p_value > 0.01
        }
        
        return self.results['bit_distribution']
    
    def runs_test(self):
        # count runs of same bits
        runs = 1
        for i in range(1, self.n):
            if self.bits[i] != self.bits[i-1]:
                runs += 1
        
        n_ones = np.sum(self.bits)
        n_zeros = self.n - n_ones
        
        # expected for random
        expected_runs = (2 * n_ones * n_zeros) / self.n + 1
        variance = (2 * n_ones * n_zeros * (2 * n_ones * n_zeros - self.n)) / (self.n**2 * (self.n - 1))
        
        if variance > 0:
            z_score = (runs - expected_runs) / np.sqrt(variance)
            p_value = 2 * (1 - stats.norm.cdf(abs(z_score)))
        else:
            z_score = 0
            p_value = 0
        
        self.results['runs_test'] = {
            'total_runs': runs,
            'expected_runs': expected_runs,
            'z_score': z_score,
            'p_value': p_value,
            'pass': abs(z_score) < 2.58
        }
        
        return self.results['runs_test']
    
    def autocorrelation_test(self, max_lag=100):
        # check if bits correlate with themselves at different lags
        x = 2 * self.bits.astype(np.int32) - 1  # convert to +1/-1
        
        autocorr = []
        for lag in range(1, min(max_lag + 1, self.n // 2)):
            if lag < self.n:
                corr = np.corrcoef(x[:-lag], x[lag:])[0, 1]
                autocorr.append(corr)
        
        max_corr = np.max(np.abs(autocorr)) if autocorr else 0
        avg_abs_corr = np.mean(np.abs(autocorr)) if autocorr else 0
        
        # should be near zero for random
        threshold = 3.0 / np.sqrt(self.n)
        
        self.results['autocorrelation'] = {
            'max_correlation': max_corr,
            'avg_abs_correlation': avg_abs_corr,
            'threshold': threshold,
            'correlations': autocorr[:20],
            'pass': max_corr < threshold
        }
        
        return self.results['autocorrelation']
    
    def shannon_entropy(self, window_size=1000):
        # calculate entropy
        p_one = np.sum(self.bits) / self.n
        p_zero = 1 - p_one
        
        if p_one > 0 and p_zero > 0:
            overall_entropy = -p_one * np.log2(p_one) - p_zero * np.log2(p_zero)
        else:
            overall_entropy = 0
        
        # windowed entropy
        window_entropies = []
        for i in range(0, self.n - window_size + 1, window_size):
            window = self.bits[i:i+window_size]
            p1 = np.sum(window) / window_size
            p0 = 1 - p1
            if p1 > 0 and p0 > 0:
                entropy = -p1 * np.log2(p1) - p0 * np.log2(p0)
                window_entropies.append(entropy)
        
        self.results['entropy'] = {
            'overall': overall_entropy,
            'min_window': np.min(window_entropies) if window_entropies else 0,
            'max_window': np.max(window_entropies) if window_entropies else 0,
            'mean_window': np.mean(window_entropies) if window_entropies else 0,
            'window_entropies': window_entropies,
            'pass': overall_entropy > 0.95
        }
        
        return self.results['entropy']
    
    def monobit_frequency_test(self):
        # nist monobit test
        x = 2 * self.bits.astype(np.int32) - 1
        s = np.sum(x)
        s_obs = abs(s) / np.sqrt(self.n)
        p_value = 2 * (1 - stats.norm.cdf(s_obs))
        
        self.results['monobit'] = {
            's_obs': s_obs,
            'p_value': p_value,
            'pass': p_value > 0.01
        }
        
        return self.results['monobit']
    
    def run_all_tests(self):
        print(f"\nanalyzing {self.n:,} bits...")
        
        # run tests
        self.bit_distribution_test()
        self.runs_test()
        self.autocorrelation_test()
        self.shannon_entropy()
        self.monobit_frequency_test()
        
        self._print_results()
        
        return self.results
    
    def _print_results(self):
        print("\ntest results:")
        print()
        
        # bit distribution
        bd = self.results['bit_distribution']
        status = "pass" if bd['pass'] else "FAIL"
        print(f"bit distribution: {status}")
        print(f"  zeros: {bd['n_zeros']:,} ({100*(1-bd['ratio_ones']):.2f}%)")
        print(f"  ones:  {bd['n_ones']:,} ({100*bd['ratio_ones']:.2f}%)")
        print(f"  p-value: {bd['p_value']:.3f}")
        
        # runs test
        rt = self.results['runs_test']
        status = "pass" if rt['pass'] else "FAIL"
        print(f"\nruns test: {status}")
        print(f"  total runs: {rt['total_runs']:,}")
        print(f"  expected: {rt['expected_runs']:.0f}")
        print(f"  z-score: {rt['z_score']:.3f}")
        
        # autocorrelation
        ac = self.results['autocorrelation']
        status = "pass" if ac['pass'] else "FAIL"
        print(f"\nautocorrelation: {status}")
        print(f"  max correlation: {ac['max_correlation']:.4f}")
        print(f"  threshold: {ac['threshold']:.4f}")
        
        # entropy
        ent = self.results['entropy']
        status = "pass" if ent['pass'] else "FAIL"
        print(f"\nshannon entropy: {status}")
        print(f"  overall: {ent['overall']:.4f} bits")
        print(f"  window avg: {ent['mean_window']:.4f}")
        
        # monobit
        mb = self.results['monobit']
        status = "pass" if mb['pass'] else "FAIL"
        print(f"\nmonobit test: {status}")
        print(f"  p-value: {mb['p_value']:.3f}")
        
        # overall
        all_pass = all(r.get('pass', False) for r in self.results.values())
        print()
        if all_pass:
            print("all tests passed - looks random!")
        else:
            failed = [k for k, v in self.results.items() if not v.get('pass', False)]
            print(f"failed tests: {', '.join(failed)}")
            print("might need to tweak the TRNG parameters")
    
    def plot_analysis(self, output_dir="plots"):
        output_dir = Path(output_dir)
        output_dir.mkdir(exist_ok=True)
        
        fig, axes = plt.subplots(2, 2, figsize=(12, 10))
        fig.suptitle('TRNG Analysis', fontsize=14)
        
        # bit distribution
        ax = axes[0, 0]
        unique, counts = np.unique(self.bits[:1000], return_counts=True)
        ax.bar(['0', '1'], [counts[0] if len(counts) > 0 else 0, 
                            counts[1] if len(counts) > 1 else 0],
               color=['blue', 'red'], alpha=0.7)
        ax.axhline(y=500, color='green', linestyle='--', alpha=0.5, label='expected')
        ax.set_title('bit distribution (first 1000)')
        ax.set_xlabel('bit')
        ax.set_ylabel('count')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        # autocorrelation
        ax = axes[0, 1]
        ac = self.results.get('autocorrelation', {})
        if 'correlations' in ac and ac['correlations']:
            lags = range(1, len(ac['correlations']) + 1)
            ax.plot(lags, ac['correlations'], 'b-', alpha=0.7)
            ax.axhline(y=0, color='black', linestyle='-', linewidth=0.5)
            ax.axhline(y=ac['threshold'], color='red', linestyle='--', alpha=0.5)
            ax.axhline(y=-ac['threshold'], color='red', linestyle='--', alpha=0.5)
            ax.set_title('autocorrelation')
            ax.set_xlabel('lag')
            ax.set_ylabel('correlation')
            ax.grid(True, alpha=0.3)
        
        # entropy over sample size
        ax = axes[1, 0]
        sample_sizes = [100, 500, 1000, 5000, 10000, 20000, 50000]
        entropies = []
        for size in sample_sizes:
            if size <= self.n:
                subset = self.bits[:size]
                p1 = np.sum(subset) / size
                p0 = 1 - p1
                if p1 > 0 and p0 > 0:
                    ent = -p1 * np.log2(p1) - p0 * np.log2(p0)
                    entropies.append(ent)
                else:
                    entropies.append(0)
        
        if entropies:
            ax.plot(sample_sizes[:len(entropies)], entropies, 'g-', marker='o')
            ax.axhline(y=1.0, color='red', linestyle='--', alpha=0.5, label='max entropy')
            ax.set_title('entropy vs sample size')
            ax.set_xlabel('bits')
            ax.set_ylabel('shannon entropy')
            ax.set_xscale('log')
            ax.legend()
            ax.grid(True, alpha=0.3)
        
        # bit pattern visualization
        ax = axes[1, 1]
        viz_size = min(10000, self.n)
        width = 100
        height = viz_size // width
        bit_matrix = self.bits[:width*height].reshape(height, width)
        
        im = ax.imshow(bit_matrix, cmap='binary', aspect='auto', interpolation='nearest')
        ax.set_title(f'bit pattern ({height}x{width})')
        ax.set_xlabel('position')
        ax.set_ylabel('row')
        plt.colorbar(im, ax=ax)
        
        plt.tight_layout()
        
        plot_file = output_dir / 'trng_analysis.png'
        plt.savefig(plot_file, dpi=120)
        print(f"\nplots saved to {plot_file}")
        
        plt.show()

def main():
    parser = argparse.ArgumentParser(description='analyze TRNG output')
    parser.add_argument('--input', type=str, default='sim/random_bits.npy',
                      help='input file')
    parser.add_argument('--output_dir', type=str, default='plots',
                      help='where to save plots')
    
    args = parser.parse_args()
    
    print("TRNG analysis")
    
    input_file = Path(args.input)
    
    if not input_file.exists():
        print(f"can't find {input_file}")
        sys.exit(1)
    
    print(f"loading {input_file}...")
    
    # load data
    if input_file.suffix == '.npy':
        bits = np.load(input_file)
    elif input_file.suffix == '.csv':
        df = pd.read_csv(input_file)
        bits = df['bit'].values if 'bit' in df else df.values.flatten()
    else:
        print(f"unknown format: {input_file.suffix}")
        sys.exit(1)
    
    print(f"loaded {len(bits):,} bits")
    
    # analyze
    analyzer = TRNGAnalyzer(bits)
    results = analyzer.run_all_tests()
    
    # make plots
    analyzer.plot_analysis(args.output_dir)
    
    print("\ndone!")

if __name__ == "__main__":
    main()