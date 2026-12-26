"""CivicTrack sensor for an ESP32 with MicroPython. The file starts by itself when the board gets power."""

import json
import network
import ntptime
import time
from umqtt.simple import MQTTClient

import sensors
import settings
from signing import sign

SECONDS = 60
EPOCH = 0 if time.gmtime(0)[0] == 1970 else 946684800  # the clock of the ESP32 starts in the year 2000


def connect_wifi():
    wifi = network.WLAN(network.STA_IF)
    wifi.active(True)
    if not wifi.isconnected():
        wifi.connect(settings.WIFI_NAME, settings.WIFI_PASSWORD)
        for _ in range(30):
            if wifi.isconnected():
                break
            time.sleep(1)
    if not wifi.isconnected():
        raise OSError("no Wi-Fi")


def connect_broker():
    client = MQTTClient(
        "sensor-%d" % settings.SENSOR_ID,
        settings.BROKER,
        user="device",
        password=settings.BROKER_PASSWORD,
        keepalive=2 * SECONDS,
    )
    client.connect()
    return client


def make_message(value):
    """The time is part of the signed text, so an old message cannot be sent again."""
    data = {"n": time.time() + EPOCH, "value": value, "battery": sensors.read_battery()}
    body = json.dumps(data).encode()
    return sign(settings.SENSOR_KEY, body) + b" " + body


def run(rounds=None):
    client = None
    while rounds is None or rounds > 0:
        try:
            if client is None:
                connect_wifi()
                ntptime.settime()
                client = connect_broker()
            value = sensors.read(settings.SENSOR_KIND)
            if value is None:
                print("No answer from the sensor, check the wires")
            else:
                topic = "civictrack/%d/reading" % settings.SENSOR_ID
                client.publish(topic, make_message(value), qos=1)
                print("Sent", value)
        except OSError as error:  # Wi-Fi or broker is gone: begin again in the next round
            print("No connection:", error)
            client = None
        if rounds is not None:
            rounds -= 1
        time.sleep(SECONDS)


if __name__ == "__main__":
    run()
