#!/usr/bin/env python3
"""
capture_serial.py — Capture random bytes from the TRNG over FTDI serial.

Usage:
    python3 scripts/capture_serial.py                     # auto-detect port, 10000 bytes
    python3 scripts/capture_serial.py -n 100000           # capture 100k bytes
    python3 scripts/capture_serial.py -p /dev/cu.usbserial-120001 -n 50000

The captured data is saved as both .npy and raw .bin for analysis.
"""

import argparse
import glob
import sys
import time

import numpy as np
import serial


def find_ulx3s_port():
    """Auto-detect ULX3S serial port on macOS."""
    candidates = glob.glob("/dev/cu.usbserial-*")
    if not candidates:
        print("No /dev/cu.usbserial-* device found.")
        print("Make sure the ULX3S is connected via US1 and recognized by macOS.")
        sys.exit(1)
    if len(candidates) > 1:
        print(f"Multiple serial devices found: {candidates}")
        print(f"Using first: {candidates[0]}")
    return candidates[0]


def main():
    parser = argparse.ArgumentParser(description="Capture TRNG bytes from ULX3S over serial")
    parser.add_argument("-p", "--port", default=None, help="Serial port (auto-detect if omitted)")
    parser.add_argument("-b", "--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    parser.add_argument("-n", "--num-bytes", type=int, default=10000, help="Number of bytes to capture")
    parser.add_argument("-o", "--output", default="sim/fpga_random", help="Output file prefix")
    args = parser.parse_args()

    port = args.port or find_ulx3s_port()
    print(f"Opening {port} at {args.baud} baud...")

    ser = serial.Serial(port, args.baud, timeout=2)
    ser.reset_input_buffer()

    print(f"Capturing {args.num_bytes} bytes... (press btn[1]/UP on the board to enable TRNG)")
    data = bytearray()
    start = time.time()

    while len(data) < args.num_bytes:
        chunk = ser.read(min(4096, args.num_bytes - len(data)))
        if chunk:
            data.extend(chunk)
            elapsed = time.time() - start
            rate = len(data) / elapsed if elapsed > 0 else 0
            print(f"\r  {len(data)}/{args.num_bytes} bytes ({rate:.0f} B/s)", end="", flush=True)

    ser.close()
    elapsed = time.time() - start
    print(f"\nDone: {len(data)} bytes in {elapsed:.1f}s ({len(data)/elapsed:.0f} B/s)")

    # Save raw binary
    bin_path = args.output + ".bin"
    with open(bin_path, "wb") as f:
        f.write(data)
    print(f"Saved raw binary: {bin_path}")

    # Save as numpy array of bits (for analysis.py compatibility)
    bits = np.unpackbits(np.frombuffer(bytes(data), dtype=np.uint8))
    npy_path = args.output + "_bits.npy"
    np.save(npy_path, bits)
    print(f"Saved {len(bits)} bits: {npy_path}")
    print(f"\nRun analysis: python3 analysis.py --input {npy_path}")


if __name__ == "__main__":
    main()
