"""tests/test_p2p.py — Integration tests for P2P network."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import unittest
import threading
import time
import json
import requests

from src.crypto.keys import generate_keypair
from src.core.transaction import Transaction
from src.p2p.node import make_app
from src.p2p.peers import PeerManager
from src.p2p.broadcast import Broadcaster


# ──────────────────────────────────────────────────────────────────
# Helper to spin up nodes in background threads
# ──────────────────────────────────────────────────────────────────

_running_servers = []

def start_node(port, difficulty=1, seed_peers=None):
    """Start a node in a daemon thread. Returns (app, chain, peer_mgr, bcast)."""
    app, chain, peer_mgr, bcast = make_app(
        port=port, difficulty=difficulty, seed_peers=seed_peers or []
    )
    import logging
    log = logging.getLogger('werkzeug')
    log.setLevel(logging.ERROR)
    t = threading.Thread(
        target=lambda: app.run(host='127.0.0.1', port=port,
                               debug=False, use_reloader=False),
        daemon=True,
    )
    t.start()
    _running_servers.append((app, t))
    # Wait for server to start
    for _ in range(20):
        try:
            r = requests.get(f'http://127.0.0.1:{port}/status', timeout=1)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.2)
    return app, chain, peer_mgr, bcast


BASE_PORT = 6100


class TestPeerManager(unittest.TestCase):

    def test_add_peer(self):
        pm = PeerManager("http://127.0.0.1:9999")
        added = pm.add("http://127.0.0.1:8000")
        self.assertTrue(added)
        self.assertIn("http://127.0.0.1:8000", pm.list())

    def test_no_self_add(self):
        pm = PeerManager("http://127.0.0.1:9999")
        added = pm.add("http://127.0.0.1:9999")
        self.assertFalse(added)
        self.assertNotIn("http://127.0.0.1:9999", pm.list())

    def test_no_duplicates(self):
        pm = PeerManager("http://127.0.0.1:9999")
        pm.add("http://127.0.0.1:8000")
        pm.add("http://127.0.0.1:8000")
        self.assertEqual(len(pm.list()), 1)

    def test_remove_peer(self):
        pm = PeerManager("http://127.0.0.1:9999")
        pm.add("http://127.0.0.1:8000")
        pm.remove("http://127.0.0.1:8000")
        self.assertNotIn("http://127.0.0.1:8000", pm.list())

    def test_merge(self):
        pm = PeerManager("http://127.0.0.1:9999")
        added = pm.merge([
            "http://127.0.0.1:8001",
            "http://127.0.0.1:8002",
            "http://127.0.0.1:9999",   # self – should be skipped
        ])
        self.assertEqual(added, 2)


class TestBroadcaster(unittest.TestCase):

    def setUp(self):
        self.pm = PeerManager("http://127.0.0.1:9999")
        self.bcast = Broadcaster(self.pm)

    def test_mark_seen(self):
        is_new = self.bcast._mark_seen("msg-1")
        self.assertTrue(is_new)
        is_new2 = self.bcast._mark_seen("msg-1")
        self.assertFalse(is_new2)

    def test_already_seen(self):
        self.bcast._mark_seen("msg-abc")
        self.assertTrue(self.bcast.already_seen("msg-abc"))
        self.assertFalse(self.bcast.already_seen("msg-xyz"))


class TestNodeAPI(unittest.TestCase):
    """Single-node API tests."""

    @classmethod
    def setUpClass(cls):
        cls.port = BASE_PORT
        cls.url  = f"http://127.0.0.1:{cls.port}"
        cls.app, cls.chain, cls.pm, cls.bcast = start_node(cls.port, difficulty=1)
        cls.alice = generate_keypair()
        cls.bob   = generate_keypair()

    def test_status(self):
        r = requests.get(f"{self.url}/status")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertIn("height", d)
        self.assertIn("tip_hash", d)

    def test_chain_endpoint(self):
        r = requests.get(f"{self.url}/chain")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertIn("blocks", d)
        self.assertGreaterEqual(d["length"], 1)

    def test_balance_zero(self):
        r = requests.get(f"{self.url}/balance/{self.alice['address']}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["balance"], 0)

    def test_mine_gives_reward(self):
        r = requests.post(f"{self.url}/mine",
                          json={"miner_address": self.alice["address"]})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["status"], "mined")

        r2 = requests.get(f"{self.url}/balance/{self.alice['address']}")
        self.assertGreater(r2.json()["balance"], 0)

    def test_submit_and_mine_transaction(self):
        # Mine to fund alice
        requests.post(f"{self.url}/mine",
                      json={"miner_address": self.alice["address"]})

        # Get alice's nonce
        nonce = requests.get(
            f"{self.url}/nonce/{self.alice['address']}"
        ).json()["next_nonce"]

        tx = Transaction(
            sender     = self.alice["address"],
            recipient  = self.bob["address"],
            amount     = 10,
            nonce      = nonce,
            public_key = self.alice["public_key"],
        )
        tx.sign(self.alice["private_key"])

        r = requests.post(f"{self.url}/transactions/new", json=tx.to_dict())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "accepted")

        # Mine it
        requests.post(f"{self.url}/mine",
                      json={"miner_address": self.alice["address"]})

        bob_balance = requests.get(
            f"{self.url}/balance/{self.bob['address']}"
        ).json()["balance"]
        self.assertEqual(bob_balance, 10)

    def test_invalid_signature_rejected(self):
        r = requests.get(f"{self.url}/nonce/{self.alice['address']}")
        nonce = r.json()["next_nonce"]

        tx = Transaction(
            sender     = self.alice["address"],
            recipient  = self.bob["address"],
            amount     = 1,
            nonce      = nonce,
            public_key = self.alice["public_key"],
        )
        tx.sign(self.alice["private_key"])
        tx.signature = "badbadbadbad"  # corrupt

        r = requests.post(f"{self.url}/transactions/new", json=tx.to_dict())
        self.assertEqual(r.status_code, 400)

    def test_peers_endpoint(self):
        r = requests.get(f"{self.url}/peers")
        self.assertEqual(r.status_code, 200)
        self.assertIn("peers", r.json())

    def test_register_peer(self):
        r = requests.post(f"{self.url}/peers/register",
                          json={"peer_url": "http://127.0.0.1:9999"})
        self.assertEqual(r.status_code, 200)


class TestMultiNodePropagation(unittest.TestCase):
    """3-node network: block and transaction propagation."""

    @classmethod
    def setUpClass(cls):
        cls.ports = [BASE_PORT + 10, BASE_PORT + 11, BASE_PORT + 12]
        cls.urls  = [f"http://127.0.0.1:{p}" for p in cls.ports]

        # Start nodes with seeds
        cls.node0 = start_node(cls.ports[0], difficulty=1)
        cls.node1 = start_node(cls.ports[1], difficulty=1,
                                seed_peers=[cls.urls[0]])
        cls.node2 = start_node(cls.ports[2], difficulty=1,
                                seed_peers=[cls.urls[0], cls.urls[1]])

        # Register nodes with each other
        for i, url_i in enumerate(cls.urls):
            for j, url_j in enumerate(cls.urls):
                if i != j:
                    try:
                        requests.post(f"{url_i}/peers/register",
                                      json={"peer_url": url_j}, timeout=2)
                    except Exception:
                        pass

        time.sleep(0.5)
        cls.alice = generate_keypair()
        cls.bob   = generate_keypair()

    def test_nodes_started(self):
        for url in self.urls:
            r = requests.get(f"{url}/status", timeout=3)
            self.assertEqual(r.status_code, 200)

    def test_block_propagates(self):
        """Mine on node0, block should propagate to node1 and node2."""
        initial_h = requests.get(f"{self.urls[1]}/status").json()["height"]

        requests.post(f"{self.urls[0]}/mine",
                      json={"miner_address": self.alice["address"]})

        time.sleep(1)  # allow propagation

        h1 = requests.get(f"{self.urls[1]}/status").json()["height"]
        h2 = requests.get(f"{self.urls[2]}/status").json()["height"]

        self.assertGreater(h1, initial_h, "Block did not propagate to node1")
        self.assertGreater(h2, initial_h, "Block did not propagate to node2")

    def test_transaction_propagates(self):
        """Submit tx to node0, it should appear in node1's mempool."""
        # Fund alice via mining on node0
        requests.post(f"{self.urls[0]}/mine",
                      json={"miner_address": self.alice["address"]})
        time.sleep(0.5)
        # Sync node1
        requests.post(f"{self.urls[1]}/sync")

        nonce = requests.get(
            f"{self.urls[0]}/nonce/{self.alice['address']}"
        ).json()["next_nonce"]

        tx = Transaction(
            sender     = self.alice["address"],
            recipient  = self.bob["address"],
            amount     = 5,
            nonce      = nonce,
            public_key = self.alice["public_key"],
        )
        tx.sign(self.alice["private_key"])

        requests.post(f"{self.urls[0]}/transactions/new", json=tx.to_dict())
        time.sleep(0.5)

        pending1 = requests.get(f"{self.urls[1]}/transactions/pending").json()
        self.assertGreater(pending1["count"], 0, "Tx not in node1 mempool")

    def test_chain_sync(self):
        """Mine 3 blocks on node0, sync with node1 via /sync."""
        for _ in range(3):
            requests.post(f"{self.urls[0]}/mine",
                          json={"miner_address": self.alice["address"]})
            time.sleep(0.1)

        requests.post(f"{self.urls[1]}/sync")
        time.sleep(0.5)

        h0 = requests.get(f"{self.urls[0]}/status").json()["height"]
        h1 = requests.get(f"{self.urls[1]}/status").json()["height"]
        self.assertEqual(h0, h1, f"Heights differ after sync: {h0} vs {h1}")


if __name__ == "__main__":
    unittest.main(verbosity=2)