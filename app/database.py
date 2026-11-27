from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, Iterable


SCHEMA = """
CREATE TABLE IF NOT EXISTS sensors (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    last_seen TEXT,
    last_temperature REAL,
    last_humidity REAL,
    last_battery REAL
);

CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sensor_id TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    temperature REAL,
    humidity REAL,
    battery REAL,
    FOREIGN KEY (sensor_id) REFERENCES sensors(id)
);

CREATE INDEX IF NOT EXISTS idx_readings_sensor_time
    ON readings(sensor_id, recorded_at);

CREATE INDEX IF NOT EXISTS idx_readings_time
    ON readings(recorded_at);
"""


class Database:
    def __init__(self, path: str | None = None) -> None:
        self.path = Path(path or os.getenv("DB_PATH", "/data/temperature.db"))

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)

    def save_reading(
        self,
        sensor_id: str,
        sensor_name: str,
        recorded_at: str,
        temperature: float | None,
        humidity: float | None,
        battery: float | None,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO sensors (
                    id, name, last_seen, last_temperature, last_humidity, last_battery
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    last_seen = excluded.last_seen,
                    last_temperature = COALESCE(excluded.last_temperature, sensors.last_temperature),
                    last_humidity = COALESCE(excluded.last_humidity, sensors.last_humidity),
                    last_battery = COALESCE(excluded.last_battery, sensors.last_battery)
                """,
                (
                    sensor_id,
                    sensor_name,
                    recorded_at,
                    temperature,
                    humidity,
                    battery,
                ),
            )
            connection.execute(
                """
                INSERT INTO readings (
                    sensor_id, recorded_at, temperature, humidity, battery
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (sensor_id, recorded_at, temperature, humidity, battery),
            )

    def list_sensors(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, name, last_seen, last_temperature, last_humidity, last_battery
                FROM sensors
                ORDER BY name COLLATE NOCASE, id
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_readings(
        self,
        start: str,
        end: str,
        metric: str,
        sensor_ids: Iterable[str] | None = None,
    ) -> list[dict[str, Any]]:
        if metric not in {"temperature", "humidity", "battery"}:
            raise ValueError(f"Unsupported metric: {metric}")

        query = f"""
            SELECT sensor_id, recorded_at, {metric} AS value
            FROM readings
            WHERE recorded_at >= ?
              AND recorded_at <= ?
              AND {metric} IS NOT NULL
        """
        parameters: list[Any] = [start, end]
        selected = [sensor_id for sensor_id in (sensor_ids or []) if sensor_id]
        if selected:
            placeholders = ", ".join("?" for _ in selected)
            query += f" AND sensor_id IN ({placeholders})"
            parameters.extend(selected)
        query += " ORDER BY recorded_at ASC"

        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [dict(row) for row in rows]
