"""Runs the real device code in MicroPython on a computer. Only the hardware is replaced (folder fake)."""

import sys

sys.path[:0] = ["/iot/test/fake", "/iot/esp32", "/iot/test"]

from signing import sign

# Test case 2 of RFC 4231
answer = b"5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"
assert sign("Jefe", b"what do ya want for nothing?") == answer

import main

main.SECONDS = 1
main.run(rounds=3)
