"""Stands in for the hardware: a bin where the garbage is 10 cm below the sensor, and a battery with 3.9 volt."""


class Pin:
    IN, OUT = 0, 1

    def __init__(self, number, mode=IN):
        self.number = number

    def value(self, on):
        pass


def time_pulse_us(pin, level, longest):
    return 580


class ADC:
    ATTN_11DB = 3

    def __init__(self, pin, atten=0):
        pass

    def read_uv(self):
        return 1950000
