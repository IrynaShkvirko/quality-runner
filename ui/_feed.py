"""The live feed behind ``GET /api/stream``: tells every connected page which runs and documents changed on disk.

It sends names, not content: the page reads what changed through the read-only API.
"""
from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable

MAX_CLIENTS = 16
BACKLOG = 100

log = logging.getLogger(__name__)


class Hub:
    """Each client has its own queue; None in it means "disconnect"."""

    def __init__(self) -> None:
        self._clients: set[queue.Queue] = set()
        self._lock = threading.Lock()
        self._closed = False

    def subscribe(self) -> queue.Queue | None:
        """None when the server is stopping or has too many clients already."""
        with self._lock:
            if self._closed or len(self._clients) >= MAX_CLIENTS:
                return None
            client: queue.Queue = queue.Queue(BACKLOG)
            self._clients.add(client)
            return client

    def unsubscribe(self, client: queue.Queue) -> None:
        with self._lock:
            self._clients.discard(client)

    def publish(self, event: dict) -> None:
        with self._lock:
            for client in list(self._clients):
                try:
                    client.put_nowait(event)
                except queue.Full:    # it stopped reading; it reconnects and reads the current state
                    self._drop(client)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            for client in list(self._clients):
                self._drop(client)

    def _drop(self, client: queue.Queue) -> None:
        self._clients.discard(client)
        while not client.empty():
            client.get_nowait()
        client.put_nowait(None)

    @property
    def size(self) -> int:
        with self._lock:
            return len(self._clients)


class Watcher:
    """Compares the files' stamps with the last look and publishes what differs.

    ``snapshot``: ``{(kind, name): stamp}``, kind "run" or "document".
    """

    def __init__(self, hub: Hub, snapshot: Callable[[], dict], interval: float = 2.0) -> None:
        self.hub = hub
        self.snapshot = snapshot
        self.interval = interval
        self._seen = snapshot()
        self._stop = threading.Event()

    def poll(self) -> None:
        now = self.snapshot()
        changed = {key for key in now.keys() | self._seen.keys() if now.get(key) != self._seen.get(key)}
        self._seen = now
        if changed:
            self.hub.publish({"runs": sorted(name for kind, name in changed if kind == "run"),
                              "documents": any(kind == "document" for kind, _ in changed)})

    def run(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.poll()
            except Exception:    # noqa: BLE001 - a file removed mid-look must not end the feed
                log.warning("could not look for changes", exc_info=True)

    def start(self) -> None:
        threading.Thread(target=self.run, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
