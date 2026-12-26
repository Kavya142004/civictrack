"""Pretends to be the demo sensors, because not everybody has the hardware: python -m app.sensor_simulator

Only sensors marked as "simulated" are used, and the app shows this mark. The messages are signed and go through the
broker in the same way as the messages of a real ESP32 (see iot/esp32).
"""

import json
import random
import time

import paho.mqtt.client as mqtt
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Complaint, Sensor
from app.db.session import get_sessionmaker
from app.services.sensors import KINDS, make_key, sign

SECONDS = 10
START = {"bin": 5.0, "drain": 15.0, "light": 42.0, "air": 35.0}


def next_value(kind: str, value: float, was_repaired: bool) -> float:
    if was_repaired:
        return START[kind]
    if kind == "bin":  # gets fuller until somebody empties it
        return min(100.0, value + random.uniform(0, 0.8))
    if kind == "light":  # works or is broken
        if value < 5:
            return 0.0
        return 0.0 if random.random() < 0.0005 else 42 + random.uniform(-1.5, 1.5)
    if value >= KINDS[kind].limit:  # a blocked drain or a fire does not go away alone
        return value + random.uniform(-0.5, 1)
    pull = (START[kind] - value) * 0.02
    return max(0.0, value + pull + random.gauss(0, 1.5 if kind == "drain" else 5))


def main() -> None:
    settings = get_settings()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set("device", settings.mqtt_device_password.get_secret_value())
    client.connect_async(settings.mqtt_host, 1883)
    client.loop_start()
    while True:
        with get_sessionmaker()() as db:
            sensors = db.scalars(select(Sensor).where(Sensor.is_simulated)).all()
            for sensor in sensors:
                # When the officer sets the complaint to "resolved", somebody emptied the bin or changed the lamp
                repaired = sensor.has_problem and db.scalar(
                    select(Complaint.id).where(
                        Complaint.sensor_id == sensor.id, Complaint.status == "resolved"
                    )
                )
                last = START[sensor.kind] if sensor.last_value is None else sensor.last_value
                value = round(next_value(sensor.kind, last, bool(repaired)), 1)
                number = max(int(time.time()), sensor.last_number + 1)
                body = json.dumps({"n": number, "value": value, "battery": sensor.battery or 100})
                signature = sign(make_key(sensor.id, sensor.key_version), body.encode())
                client.publish(f"civictrack/{sensor.id}/reading", f"{signature} {body}", qos=1)
        time.sleep(SECONDS)


if __name__ == "__main__":
    main()
