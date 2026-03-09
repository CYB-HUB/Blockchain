"""
Peer management.

A peer is identified by its base URL, e.g. "http://127.0.0.1:5001"
"""
import threading
from typing import Set, List


class PeerManager:
    def __init__(self, own_url: str):
        self.own_url = own_url.rstrip('/')
        self._peers: Set[str] = set()
        self._lock  = threading.Lock()

    def add(self, url: str) -> bool:
        """Add a peer. Returns True if newly added."""
        url = url.rstrip('/')
        if url == self.own_url:
            return False
        with self._lock:
            if url not in self._peers:
                self._peers.add(url)
                return True
            return False

    def remove(self, url: str) -> None:
        with self._lock:
            self._peers.discard(url.rstrip('/'))

    def list(self) -> List[str]:
        with self._lock:
            return list(self._peers)

    def merge(self, urls: List[str]) -> int:
        """Add multiple peers, return count of new ones."""
        added = 0
        for url in urls:
            if self.add(url):
                added += 1
        return added

    def __len__(self):
        return len(self._peers)

    def __repr__(self):
        return f"PeerManager(own={self.own_url}, peers={self.list()})"