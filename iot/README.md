# CivicTrack sensors

The code in `esp32/` runs with [MicroPython](https://micropython.org/download/ESP32_GENERIC/) on an ESP32, a small board
with Wi-Fi for about 400 rupees.

| Kind | Part | What it measures |
| --- | --- | --- |
| `bin` | HC-SR04 (ultrasound) in the lid | distance to the garbage, so how full the bin is |
| `drain` | HC-SR04 under the grid (or the waterproof JSN-SR04T) | distance to the water, so the water level |
| `light` | ACS712-5A (current sensor) | power of a 24 volt LED lamp |
| `air` | Sharp GP2Y1010 | fine dust |

## Wires for bin and drain

| HC-SR04 | ESP32 |
| --- | --- |
| VCC | 5V (VIN) |
| GND | GND |
| TRIG | GPIO 5 |
| ECHO | GPIO 18 over a divider: 1 kΩ from ECHO to the pin, 2 kΩ from the pin to GND |

The divider is necessary: ECHO has 5 volt, the pins of the ESP32 allow only 3.3 volt. The analog parts (`light`, `air`)
use GPIO 34, also with a divider. The battery uses GPIO 35 with two resistors of 100 kΩ.

## Start

1. In CivicTrack: sign in as admin, open **City sensors**, **Add a sensor**, and copy the settings.
2. Save them as `esp32/settings.py` and fill in the Wi-Fi and the address of the computer. In your network the port 1883
   of this computer must be open.
3. Copy the files to the board:

```bash
pip install mpremote
```

```bash
mpremote connect auto fs cp esp32/main.py esp32/sensors.py esp32/signing.py esp32/settings.py :
```

```bash
mpremote connect auto reset
```

After one minute the sensor changes from "No message yet" to "Normal".

## Test without hardware

`test/run.py` starts the same files in MicroPython on the computer. Only the pins and the Wi-Fi are replaced. It needs
`esp32/settings.py`, the running application and the MQTT library that is already on the board:

```bash
curl -L --create-dirs -o test/umqtt/simple.py https://raw.githubusercontent.com/micropython/micropython-lib/master/micropython/umqtt.simple/umqtt/simple.py
```

```bash
docker run --rm --network host -v "$PWD:/iot" micropython/unix /iot/test/run.py
```

## What was tested

- The device code, the signature and the way through the broker into the database: yes, in MicroPython on a computer.
- The wires and the numbers of the real parts: **no**, there was no hardware. Check the first values with a ruler and
  change the numbers in `sensors.py` if necessary.
- The broker uses no encryption. The signature stops wrong messages, but others in the same network could read the values.
  For a use over the internet add a TLS listener to `mqtt/mosquitto.conf`.
