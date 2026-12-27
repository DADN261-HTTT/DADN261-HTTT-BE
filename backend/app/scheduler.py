from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Callable, Awaitable

from apscheduler.schedulers.asyncio import AsyncIOScheduler

logger = logging.getLogger("dadn.scheduler")

StaleCallback = Callable[[int, str, datetime | None], Awaitable[None]]


class TelemetryScheduler:
    def __init__(
        self,
        fetch_latest_heartbeats: Callable[[], Awaitable[list[tuple[int, str, datetime | None]]]],
        on_device_stale: StaleCallback,
        stale_after_seconds: int = 120,
        check_interval_seconds: int = 30,
    ) -> None:
        self.fetch_latest_heartbeats = fetch_latest_heartbeats
        self.on_device_stale = on_device_stale
        self.stale_after = timedelta(seconds=stale_after_seconds)
        self.check_interval_seconds = check_interval_seconds
        self.scheduler = AsyncIOScheduler(timezone="UTC")
        self._alerted_devices: set[int] = set()

    async def check_stale_devices(self) -> None:
        now = datetime.now(timezone.utc)
        rows = await self.fetch_latest_heartbeats()

        for device_id, feed_key, last_seen in rows:
            if last_seen is not None and last_seen.tzinfo is None:
                last_seen = last_seen.replace(tzinfo=timezone.utc)

            is_stale = last_seen is None or (now - last_seen) > self.stale_after
            if is_stale and device_id not in self._alerted_devices:
                self._alerted_devices.add(device_id)
                logger.warning("Thiết bị %s (%s) mất tín hiệu, lần cuối: %s", device_id, feed_key, last_seen)
                await self.on_device_stale(device_id, feed_key, last_seen)
            elif not is_stale and device_id in self._alerted_devices:
                self._alerted_devices.remove(device_id)
                logger.info("Thiết bị %s (%s) đã có tín hiệu trở lại", device_id, feed_key)

    def start(self) -> None:
        if not self.scheduler.running:
            self.scheduler.add_job(
                self.check_stale_devices,
                trigger="interval",
                seconds=self.check_interval_seconds,
                id="check_stale_devices",
                replace_existing=True,
            )
            self.scheduler.start()

    def shutdown(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)