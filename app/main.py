from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .database import Database
from .mqtt_client import MqttCollector


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

BASE_DIR = Path(__file__).resolve().parent
database = Database()
collector = MqttCollector(database)


def parse_timestamp(value: str | None, fallback: datetime) -> datetime:
    if not value:
        return fallback
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=f"Invalid timestamp: {value}") from error
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def timestamp_string(value: datetime) -> str:
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def downsample(points: list[dict], target: int = 1200) -> list[dict]:
    if len(points) <= target:
        return points

    result: list[dict] = []
    for bucket_index in range(target):
        bucket_start = round(bucket_index * len(points) / target)
        bucket_end = round((bucket_index + 1) * len(points) / target)
        bucket = points[bucket_start:bucket_end]
        if not bucket:
            continue
        values = [item["value"] for item in bucket]
        result.append(
            {
                "timestamp": bucket[len(bucket) // 2]["timestamp"],
                "value": round(sum(values) / len(values), 3),
            }
        )
    return result


@asynccontextmanager
async def lifespan(_: FastAPI):
    database.initialize()
    collector.start()
    yield
    collector.stop()


app = FastAPI(title="Temperature Charts", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/", response_class=FileResponse)
def index() -> FileResponse:
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "mqtt_connected": collector.connected}


@app.get("/api/sensors")
def sensors() -> list[dict]:
    return database.list_sensors()


@app.get("/api/readings")
def readings(
    from_timestamp: str | None = Query(default=None, alias="from"),
    to_timestamp: str | None = Query(default=None, alias="to"),
    metric: Literal["temperature", "humidity", "battery"] = "temperature",
    sensor_ids: str | None = Query(default=None),
) -> dict:
    now = datetime.now(timezone.utc)
    start = parse_timestamp(from_timestamp, now - timedelta(hours=24))
    end = parse_timestamp(to_timestamp, now)
    if start > end:
        raise HTTPException(status_code=400, detail="The 'from' timestamp must be before 'to'")

    selected_ids = [item.strip() for item in (sensor_ids or "").split(",") if item.strip()]
    rows = []
    if sensor_ids is None or selected_ids:
        rows = database.get_readings(
            start=timestamp_string(start),
            end=timestamp_string(end),
            metric=metric,
            sensor_ids=selected_ids if sensor_ids is not None else None,
        )
    sensor_list = database.list_sensors()
    names = {sensor["id"]: sensor["name"] for sensor in sensor_list}
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["sensor_id"], []).append(
            {"timestamp": row["recorded_at"], "value": row["value"]}
        )

    ids = selected_ids if sensor_ids is not None else [sensor["id"] for sensor in sensor_list]
    series = [
        {
            "sensor_id": sensor_id,
            "name": names.get(sensor_id, sensor_id),
            "points": downsample(grouped.get(sensor_id, [])),
        }
        for sensor_id in ids
    ]
    return {
        "from": timestamp_string(start),
        "to": timestamp_string(end),
        "metric": metric,
        "series": series,
    }
