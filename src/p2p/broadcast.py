"""
Message broadcast with anti-loop deduplication.

Each message carries a unique `msg_id`.  A node that has already seen a
msg_id will silently drop it, preventing infinite loops in the gossip
network.
"""
import uuid
import threading
import logging
from typing import Set, Callable
import requests

logger = logging.getLogger(__name__)

SEEN_CAPACITY = 10_000   # max number of msg_ids kept in memory
REQUEST_TIMEOUT = 3      # seconds


class Broadcaster:
    def __init__(self, peer_manager):
        self.peers     = peer_manager
        self._seen:    Set[str] = set()
        self._lock     = threading.Lock()

    # ──────────────────────────────────────────
    # Seen-message tracking (anti-loop)
    # ──────────────────────────────────────────

    def _mark_seen(self, msg_id: str) -> bool:
        """
        Mark a message as seen.
        Returns True if it was NEW (not previously seen).
        """
        with self._lock:
            if msg_id in self._seen:
                return False
            self._seen.add(msg_id)
            # Evict oldest if too large (simple eviction: clear half)
            if len(self._seen) > SEEN_CAPACITY:
                items = list(self._seen)
                self._seen = set(items[SEEN_CAPACITY // 2:])
            return True

    def already_seen(self, msg_id: str) -> bool:
        with self._lock:
            return msg_id in self._seen

    # ──────────────────────────────────────────
    # Broadcasting
    # ──────────────────────────────────────────

    def broadcast(self, endpoint: str, payload: dict, msg_id: str = None) -> None:
        """
        Send payload to all known peers at `endpoint` in background threads.
        `msg_id` is embedded in the payload for dedup.
        """
        if msg_id is None:
            msg_id = str(uuid.uuid4())

        self._mark_seen(msg_id)
        payload_with_id = {**payload, "msg_id": msg_id}

        for peer_url in self.peers.list():
            target = f"{peer_url}{endpoint}"
            t = threading.Thread(
                target=self._send_one,
                args=(target, payload_with_id),
                daemon=True,
            )
            t.start()

    def _send_one(self, url: str, payload: dict) -> None:
        try:
            requests.post(url, json=payload, timeout=REQUEST_TIMEOUT)
        except Exception as e:
            logger.debug(f"Broadcast to {url} failed: {e}")

    # ──────────────────────────────────────────
    # Peer discovery helpers
    # ──────────────────────────────────────────

    def fetch_peers(self, peer_url: str) -> list:
        """Ask a peer for its peer list."""
        try:
            r = requests.get(f"{peer_url}/peers", timeout=REQUEST_TIMEOUT)
            if r.status_code == 200:
                return r.json().get("peers", [])
        except Exception:
            pass
        return []

    def fetch_chain(self, peer_url: str) -> list:
        """Fetch full chain from a peer."""
        try:
            r = requests.get(f"{peer_url}/chain", timeout=10)
            if r.status_code == 200:
                return r.json().get("blocks", [])
        except Exception:
            pass
        return []