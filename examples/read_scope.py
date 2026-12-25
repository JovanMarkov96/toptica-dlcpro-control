"""
Read and plot the DLC Pro scope trace (absorption spectrum + lock-in error signal).

The scope is already configured by the Toptica GUI to show:
  Channel 1 (red):  Lock Input = absorption signal
  Channel 2 (blue): Lock-In Output = error signal (dispersive)
  X axis:           PC Voltage (piezo voltage)

This script reads that binary data, decodes it, and optionally plots it.

Usage:
    python examples/read_scope.py
    python examples/read_scope.py --port COM3 --plot
    python examples/read_scope.py --save trace.npz
"""

import argparse
import sys
import os
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from toptica_dlcpro.dlc_interface import DLCProInterface


def read_one_trace(dlc: DLCProInterface):
    """Read a single scope frame. Returns (piezo_v, absorption, error_signal)."""
    x, ch1, ch2 = dlc.read_scope_arrays()
    return x, ch1, ch2


def print_trace_stats(x, ch1, ch2):
    import numpy as np
    print(f"\n--- Scope trace ---")
    if len(x):
        print(f"  Piezo X:    {x.min():.4f} … {x.max():.4f} V  ({len(x)} pts)")
    if len(ch1):
        print(f"  Absorption: {ch1.min():.5f} … {ch1.max():.5f}  (peak-peak {ch1.max()-ch1.min():.5f})")
    if len(ch2):
        print(f"  Error sig:  {ch2.min():.5f} … {ch2.max():.5f}  (RMS {ch2.std():.5f})")
        # Estimate lock quality: error signal RMS near zero-crossing
        near_zero = ch2[abs(ch2) < ch2.std()]
        print(f"  Lock RMS (near zero): {near_zero.std():.5f}")


def plot_trace(x, ch1, ch2, title='DLC Pro Scope'):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not available — skipping plot")
        return

    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(10, 7))
    fig.suptitle(title)

    if len(x) and len(ch1):
        ax1.plot(x, ch1, 'r-', lw=0.8, label='Absorption (Lock Input)')
        ax1.set_ylabel('Signal (V)')
        ax1.legend(loc='upper right')
        ax1.grid(True, alpha=0.3)

    if len(x) and len(ch2):
        ax2.plot(x, ch2, 'b-', lw=0.8, label='Error signal (Lock-In Out)')
        ax2.axhline(0, color='k', lw=0.5, ls='--')
        ax2.set_ylabel('Error signal (V)')
        ax2.set_xlabel('Piezo Voltage (V)')
        ax2.legend(loc='upper right')
        ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.show()


def continuous_read(dlc: DLCProInterface, interval_s: float = 0.5, n: int = 20):
    """Read scope repeatedly and print error signal RMS — a simple lock quality monitor."""
    import numpy as np
    print(f"\nMonitoring lock quality ({n} reads, {interval_s}s interval) — Ctrl-C to stop\n")
    try:
        for i in range(n):
            x, ch1, ch2 = read_one_trace(dlc)
            rms = float(np.std(ch2)) if len(ch2) else float('nan')
            piezo = float(np.mean(x)) if len(x) else float('nan')
            lock_txt = dlc.get_lock_state_text() or '?'
            print(f"  [{i+1:3d}] piezo={piezo:.4f}V  err_rms={rms:.5f}V  lock={lock_txt}")
            time.sleep(interval_s)
    except KeyboardInterrupt:
        print("\nStopped.")


def main():
    parser = argparse.ArgumentParser(description='Read DLC Pro scope trace')
    parser.add_argument('--port', default='COM3')
    parser.add_argument('--host', default=None)
    parser.add_argument('--plot', action='store_true', help='Show matplotlib plot')
    parser.add_argument('--monitor', action='store_true', help='Continuously monitor lock quality')
    parser.add_argument('--save', default=None, help='Save trace to .npz file')
    args = parser.parse_args()

    with DLCProInterface(port=args.port, host=args.host) as dlc:
        print(f"Connected. FW={dlc.get_firmware_version()}  Serial={dlc.get_serial_number()}")
        print(f"Lock state: {dlc.get_lock_state_text()}")
        print(f"Piezo: {dlc.get_piezo_voltage_actual():.4f} V")
        print(f"Scope ch1 signal: {dlc.get_scope_channel1_signal()}")
        print(f"Scope ch2 signal: {dlc.get_scope_channel2_signal()}")
        print(f"Scope X signal:   {dlc.get_scope_x_signal()}")

        if args.monitor:
            continuous_read(dlc)
            return

        x, ch1, ch2 = read_one_trace(dlc)

        if len(x) == 0:
            print("\nNo scope data returned. Check DLC Pro connection and scope configuration.")
            return

        print_trace_stats(x, ch1, ch2)

        if args.save:
            import numpy as np
            np.savez(args.save, x=x, ch1=ch1, ch2=ch2)
            print(f"\nSaved to {args.save}")

        if args.plot:
            plot_trace(x, ch1, ch2)


if __name__ == '__main__':
    main()
