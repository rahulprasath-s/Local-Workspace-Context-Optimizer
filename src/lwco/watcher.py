from __future__ import annotations

from collections.abc import Callable
from typing import Any
import time

from .capsule import snapshot_fingerprint
from .config import OptimizerConfig
from .scanner import scan_workspace


SnapshotHandler = Callable[[dict[str, Any]], None]


def run_polling_watch(
    config: OptimizerConfig,
    on_change: SnapshotHandler,
    *,
    interval_seconds: float = 2.0,
    once: bool = False,
) -> None:
    last_fingerprint = ""
    while True:
        snapshot = scan_workspace(config)
        fingerprint = snapshot_fingerprint(snapshot)
        if fingerprint != last_fingerprint:
            on_change(snapshot)
            last_fingerprint = fingerprint
        if once:
            return
        time.sleep(interval_seconds)
