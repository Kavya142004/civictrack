# Copy to settings.py. The app shows the first three lines when an admin adds a sensor. Never commit settings.py.
SENSOR_ID = 1
SENSOR_KIND = "bin"  # bin, drain, light or air
SENSOR_KEY = ""

WIFI_NAME = ""
WIFI_PASSWORD = ""
BROKER = "192.168.1.20"  # the computer with CivicTrack
BROKER_PASSWORD = ""  # MQTT_DEVICE_PASSWORD from .env
