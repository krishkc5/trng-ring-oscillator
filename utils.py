#!/usr/bin/env python3
"""
utils.py - extra tests and helper functions
"""

import numpy as np
from scipy import stats
from collections import Counter
import hashlib

class NISTTests:
    # more nist tests if you want them
    
    @staticmethod
    def frequency_test_within_block(bits, block_size=128):
        n = len(bits)
        n_blocks = n // block_size
        
        if n_blocks == 0:
            return {'pass': False, 'error': 'not enough data'}
        
        chi_squared = 0
        for i in range(n_blocks):
            block = bits[i * block_size:(i + 1) * block_size]
            pi = np.sum(block) / block_size
            chi_squared += (pi - 0.5) ** 2
        
        chi_squared *= 4 * block_size
        p_value = 1 - stats.chi2.cdf(chi_squared, n_blocks)
        
        return {
            'test': 'frequency within block',
            'n_blocks': n_blocks,
            'block_size': block_size,
            'chi_squared': chi_squared,
            'p_value': p_value,
            'pass': p_value > 0.01
        }
    
    @staticmethod
    def longest_run_of_ones(bits):
        n = len(bits)
        
        # need different params based on length
        if n < 128:
            return {'pass': False, 'error': 'too short'}
        elif n < 6272:
            M = 8
            K = 3
            N = 16
            pi = [0.2148, 0.3672, 0.2305, 0.1875]
        elif n < 750000:
            M = 128
            K = 5
            N = 49
            pi = [0.1174, 0.2430, 0.2493, 0.1752, 0.1027, 0.1124]
        else:
            M = 10000
            K = 6
            N = 75
            pi = [0.0882, 0.2092, 0.2483, 0.1933, 0.1208, 0.0675, 0.0727]
        
        # find longest runs
        nu = [0] * (K + 1)
        for i in range(N):
            if i * M + M > n:
                break
            block = bits[i * M:(i + 1) * M]
            
            # find longest run in this block
            max_run = 0
            current_run = 0
            for bit in block:
                if bit == 1:
                    current_run += 1
                    max_run = max(max_run, current_run)
                else:
                    current_run = 0
            
            # categorize by block size
            if M == 8:
                if max_run <= 1:   nu[0] += 1
                elif max_run == 2: nu[1] += 1
                elif max_run == 3: nu[2] += 1
                else:              nu[3] += 1
            elif M == 128:
                if max_run <= 4:   nu[0] += 1
                elif max_run == 5: nu[1] += 1
                elif max_run == 6: nu[2] += 1
                elif max_run == 7: nu[3] += 1
                elif max_run == 8: nu[4] += 1
                else:              nu[5] += 1
            else:  # M == 10000
                if max_run <= 10:   nu[0] += 1
                elif max_run == 11: nu[1] += 1
                elif max_run == 12: nu[2] += 1
                elif max_run == 13: nu[3] += 1
                elif max_run == 14: nu[4] += 1
                elif max_run == 15: nu[5] += 1
                else:               nu[6] += 1
        
        # chi squared
        chi_squared = 0
        for i in range(K + 1):
            if i < len(pi):
                chi_squared += (nu[i] - N * pi[i]) ** 2 / (N * pi[i])
        
        p_value = 1 - stats.chi2.cdf(chi_squared, K)
        
        return {
            'test': 'longest run',
            'chi_squared': chi_squared,
            'p_value': p_value,
            'pass': p_value > 0.01
        }
    
    @staticmethod
    def spectral_test(bits):
        # dft test
        n = len(bits)
        
        # convert to +1/-1
        x = 2 * bits.astype(np.int32) - 1
        
        # compute dft
        S = np.fft.fft(x)
        M = np.abs(S[:n//2])
        
        # test statistic
        T = np.sqrt(np.log(1/0.05) * n)
        N0 = 0.95 * n / 2
        
        N1 = np.sum(M < T)
        
        d = (N1 - N0) / np.sqrt(n * 0.95 * 0.05 / 4)
        p_value = 2 * (1 - stats.norm.cdf(abs(d)))
        
        return {
            'test': 'spectral',
            'peaks_below_threshold': N1,
            'expected': N0,
            'p_value': p_value,
            'pass': p_value > 0.01
        }


class BitstreamConverter:
    # convert between different formats
    
    @staticmethod
    def bits_to_bytes(bits):
        n_bytes = len(bits) // 8
        bytes_array = np.zeros(n_bytes, dtype=np.uint8)
        
        for i in range(n_bytes):
            byte_bits = bits[i*8:(i+1)*8]
            bytes_array[i] = np.packbits(byte_bits)[0]
        
        return bytes_array
    
    @staticmethod
    def bytes_to_bits(bytes_array):
        return np.unpackbits(bytes_array)
    
    @staticmethod
    def bits_to_hex(bits):
        bytes_array = BitstreamConverter.bits_to_bytes(bits)
        return bytes_array.hex()


class EntropyExtractor:
    # post-processing to improve randomness
    
    @staticmethod
    def von_neumann_extraction(bits):
        # takes pairs: 01->0, 10->1, 00/11->discard
        extracted = []
        i = 0
        
        while i < len(bits) - 1:
            if bits[i] != bits[i+1]:
                extracted.append(bits[i+1])
            i += 2
        
        return np.array(extracted, dtype=np.uint8)
    
    @staticmethod
    def xor_extraction(bits, block_size=2):
        # xor blocks together
        n_blocks = len(bits) // block_size
        extracted = np.zeros(n_blocks, dtype=np.uint8)
        
        for i in range(n_blocks):
            block = bits[i*block_size:(i+1)*block_size]
            extracted[i] = np.bitwise_xor.reduce(block)
        
        return extracted


class QualityMetrics:
    @staticmethod
    def min_entropy(bits, block_size=8):
        # conservative entropy estimate
        n_blocks = len(bits) // block_size
        
        if n_blocks == 0:
            return 0
        
        # count block patterns
        blocks = []
        for i in range(n_blocks):
            block = bits[i*block_size:(i+1)*block_size]
            block_val = sum(b * (2**j) for j, b in enumerate(block))
            blocks.append(block_val)
        
        counter = Counter(blocks)
        max_count = max(counter.values())
        
        p_max = max_count / n_blocks
        if p_max == 1:
            return 0
        
        min_entropy_per_block = -np.log2(p_max)
        min_entropy_per_bit = min_entropy_per_block / block_size
        
        return min_entropy_per_bit
    
    @staticmethod
    def compression_ratio(bits):
        # good random data shouldn't compress well
        import zlib
        
        bytes_data = BitstreamConverter.bits_to_bytes(bits)
        compressed = zlib.compress(bytes_data.tobytes())
        
        ratio = len(compressed) / len(bytes_data) if len(bytes_data) > 0 else 0
        return {
            'test': 'compression ratio',
            'compressed_size': len(compressed),
            'original_size': len(bytes_data),
            'ratio': ratio,
            'pass': ratio > 0.9  # heuristic: random data should not compress much
        }