"""Reads the parts that are connected to the ESP32. The wires are described in README.md."""

import time
from machine import ADC, Pin, time_pulse_us

BIN_DEPTH_CM = 100  # from the sensor in the lid to the bottom
DRAIN_DEPTH_CM = 150  # from the sensor under the grid to the bottom
TRIGGER, ECHO, ANALOG, BATTERY = 5, 18, 34, 35


def median(values):
    values = sorted(values)
    return values[len(values) // 2]


def measure_distance():
    """HC-SR04: sends ultrasound and measures the time until the echo. Sound needs 58 microseconds for 1 cm and back."""
    trigger, echo = Pin(TRIGGER, Pin.OUT), Pin(ECHO, Pin.IN)
    distances = []
    for _ in range(5):
        trigger.value(0)
        time.sleep_us(5)
        trigger.value(1)
        time.sleep_us(10)
        trigger.value(0)
        duration = time_pulse_us(echo, 1, 30000)
        if duration > 0:  # negative means: no echo
            distances.append(duration / 58)
        time.sleep_ms(60)
    return median(distances) if len(distances) >= 3 else None


def read_voltage(pin):
    adc = ADC(Pin(pin), atten=ADC.ATTN_11DB)
    return median([adc.read_uv() for _ in range(9)]) / 1000000


def read(kind):
    if kind in ("bin", "drain"):
        distance = measure_distance()
        if distance is None:
            return None
        if kind == "bin":
            return round(min(100, max(0, 100 * (1 - distance / BIN_DEPTH_CM))), 1)
        return round(max(0, DRAIN_DEPTH_CM - distance), 1)
    if kind == "light":  # current sensor ACS712-5A: 0.185 volt for 1 ampere, for a lamp with 24 volt direct current
        ampere = abs(read_voltage(ANALOG) - 1.65) / 0.123  # behind the divider 0.185 becomes 0.123
        return round(24 * ampere, 1)
    if kind == "air":  # Sharp GP2Y1010: 0.5 volt for every 100 micrograms, 0.6 volt with clean air
        return round(max(0, (read_voltage(ANALOG) - 0.6) * 200), 1)
    raise ValueError("unknown kind: " + kind)


def read_battery():
    """Lithium battery behind a 1:2 divider: 3.3 volt is empty, 4.2 volt is full."""
    volt = 2 * read_voltage(BATTERY)
    return min(100, max(0, round((volt - 3.3) / 0.9 * 100)))
