from toptica_dlcpro import TopticaDLCpro, ConnectionType


def main() -> None:
    # Replace with your instrument's IP address or COM port
    with TopticaDLCpro(host='192.168.178.1') as dlc:
        print(dlc.identify())

        temp = dlc.get_temperature()
        temp_sp = dlc.get_temperature_setpoint()
        current = dlc.get_current()
        current_sp = dlc.get_current_setpoint()
        emission = dlc.get_emission()
        keyswitch = dlc.get_keyswitch()

        print(f"Temperature:      {temp:.3f} °C  (setpoint: {temp_sp:.3f} °C)")
        print(f"Current:          {current:.3f} mA  (setpoint: {current_sp:.3f} mA)")
        print(f"Emission:         {'ON' if emission else 'OFF'}")
        print(f"Key switch:       {'ON' if keyswitch else 'OFF'}")


if __name__ == "__main__":
    main()
