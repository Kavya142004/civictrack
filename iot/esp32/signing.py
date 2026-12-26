"""HMAC-SHA256. MicroPython has sha256 but no hmac module, so the few steps are written here."""

import binascii
import hashlib


def sign(key, body):
    key = key.encode()
    if len(key) > 64:
        key = hashlib.sha256(key).digest()
    key += bytes(64 - len(key))
    inner = hashlib.sha256(bytes(b ^ 0x36 for b in key) + body).digest()
    return binascii.hexlify(hashlib.sha256(bytes(b ^ 0x5C for b in key) + inner).digest())
