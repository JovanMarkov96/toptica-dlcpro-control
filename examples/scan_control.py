from toptica_dlcpro import TopticaDLCpro, ScanWaveform


def main() -> None:
    # Replace with your instrument's IP address or COM port
    with TopticaDLCpro(host='192.168.178.1') as dlc:
        print("Current scan state:")
        print(f"  Enabled:   {dlc.get_scan_enabled()}")
        print(f"  Frequency: {dlc.get_scan_frequency():.3f} Hz")
        print(f"  Amplitude: {dlc.get_scan_amplitude():.3f} V")
        print(f"  Offset:    {dlc.get_scan_offset():.3f} V")
        print(f"  Waveform:  {dlc.get_scan_waveform()}")

        # Configure a 10 Hz triangle scan with 1 V amplitude
        dlc.set_scan_waveform(ScanWaveform.TRIANGLE)
        dlc.set_scan_frequency(10.0)
        dlc.set_scan_amplitude(1.0)
        dlc.set_scan_offset(0.0)
        dlc.set_scan_enabled(True)

        print("\nScan started. Press Enter to stop.")
        input()

        dlc.set_scan_enabled(False)
        print("Scan stopped.")


if __name__ == "__main__":
    main()
