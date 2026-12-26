"""Own process that receives the messages of all sensors from the MQTT broker: python -m app.sensor_listener"""

import logging

import paho.mqtt.client as mqtt

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.db.session import get_sessionmaker
from app.services.sensors import read_message

TOPIC = "civictrack/+/reading"
logger = logging.getLogger("app.sensors")


def on_connect(client: mqtt.Client, _data, _flags, reason, _properties) -> None:
    logger.info("Connected to the broker: %s", reason)
    client.subscribe(TOPIC, qos=1)


def on_message(_client, _data, message: mqtt.MQTTMessage) -> None:
    try:
        with get_sessionmaker()() as db:
            read_message(db, message.topic, message.payload)
    except AppError as error:
        logger.warning("Refused a message on %s: %s", message.topic, error)
    except Exception:  # one broken message or a short database problem must not stop the listener
        logger.exception("Could not save a message on %s", message.topic)


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    # With a fixed name and clean_session=False the broker keeps messages while this process restarts
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id="civictrack-server", clean_session=False
    )
    client.username_pw_set("server", settings.mqtt_password.get_secret_value())
    client.on_connect, client.on_message = on_connect, on_message
    client.connect_async(settings.mqtt_host, 1883)
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
