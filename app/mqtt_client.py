from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from typing import Any

import paho.mqtt.client as mqtt

from .database import Database


LOGGER = logging.getLogger(__name__)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def as_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class MqttCollector:
    def __init__(self, database: Database) -> None:
        self.database = database
        self.host = os.getenv("MQTT_HOST", "mosquitto")
        self.port = int(os.getenv("MQTT_PORT", "1883"))
        self.base_topic = os.getenv("MQTT_BASE_TOPIC", "zigbee2mqtt").strip("/")
        self._connected = False
        self._lock = threading.Lock()
        self._client: mqtt.Client | None = None

    @property
    def connected(self) -> bool:
        with self._lock:
            return self._connected

    def start(self) -> None:
        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="temperature-charts-collector",
        )
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client = client

        try:
            client.connect_async(self.host, self.port, keepalive=60)
            client.loop_start()
            LOGGER.info("MQTT collector started; broker=%s:%s", self.host, self.port)
        except Exception:
            LOGGER.exception("Could not start MQTT collector")

    def stop(self) -> None:
        client = self._client
        if client is None:
            return
        try:
            client.loop_stop()
            client.disconnect()
        except Exception:
            LOGGER.exception("Error while stopping MQTT collector")
        finally:
            with self._lock:
                self._connected = False

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: Any,
        reason_code: Any,
        properties: Any,
    ) -> None:
        with self._lock:
            self._connected = not getattr(reason_code, "is_failure", False)
        if self.connected:
            topic = f"{self.base_topic}/#"
            client.subscribe(topic)
            LOGGER.info("Connected to MQTT; subscribed to %s", topic)
        else:
            LOGGER.error("MQTT connection failed: %s", reason_code)

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: Any,
        reason_code: Any,
        properties: Any,
    ) -> None:
        with self._lock:
            self._connected = False
        LOGGER.warning("Disconnected from MQTT: %s", reason_code)

    def _on_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        message: mqtt.MQTTMessage,
    ) -> None:
        prefix = f"{self.base_topic}/"
        if not message.topic.startswith(prefix):
            return

        sensor_id = message.topic[len(prefix) :].strip("/")
        if not sensor_id or sensor_id.startswith("bridge/") or "/" in sensor_id:
            return

        try:
            payload = json.loads(message.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            LOGGER.debug("Ignoring non-JSON MQTT payload from %s", message.topic)
            return
        if not isinstance(payload, dict):
            return

        temperature = as_number(payload.get("temperature"))
        humidity = as_number(payload.get("humidity"))
        battery = as_number(payload.get("battery"))
        if temperature is None and humidity is None and battery is None:
            return

        timestamp = utc_now()
        try:
            self.database.save_reading(
                sensor_id=sensor_id,
                sensor_name=sensor_id,
                recorded_at=timestamp,
                temperature=temperature,
                humidity=humidity,
                battery=battery,
            )
            LOGGER.debug("Stored reading from %s: %s", sensor_id, payload)
        except Exception:
            LOGGER.exception("Could not save reading from %s", sensor_id)
