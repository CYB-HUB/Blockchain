"""
P2P Node — Flask HTTP API.

Endpoints:
  GET  /status               node info
  GET  /chain                full chain
  GET  /peers                known peers
  POST /peers/register       register a new peer
  GET  /balance/<address>    account balance
  GET  /nonce/<address>      next nonce for address
  POST /transactions/new     submit a signed transaction
  GET  /transactions/pending pending mempool
  POST /blocks/new           receive a mined block from a peer
  POST /mine                 mine pending transactions (local trigger)
  POST /sync                 trigger chain sync with peers

All POST bodies are JSON.
"""
import logging
import threading
import uuid
from typing import Optional

from flask import Flask, jsonify, request

from ..core.chain import Blockchain
from ..core.block import Block
from ..core.transaction import Transaction
from .peers import PeerManager
from .broadcast import Broadcaster

logger = logging.getLogger(__name__)


def make_app(
    port:       int,
    difficulty: int = 2,
    seed_peers: list = None,
) -> tuple:
    """
    Factory — returns (Flask app, Blockchain, PeerManager, Broadcaster).
    Call app.run(port=port) to start the node.
    """
    own_url   = f"http://127.0.0.1:{port}"
    chain     = Blockchain(difficulty=difficulty)
    peer_mgr  = PeerManager(own_url)
    bcast     = Broadcaster(peer_mgr)

    app = Flask(__name__)
    app.logger.setLevel(logging.WARNING)

    # ────────────────────────────────────────────────────────────
    # CORS — allow any origin (for frontend dev)
    # ────────────────────────────────────────────────────────────
    @app.after_request
    def add_cors(resp):
        resp.headers["Access-Control-Allow-Origin"]  = "*"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
        resp.headers["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
        return resp

    @app.route('/', defaults={'path': ''}, methods=['OPTIONS'])
    @app.route('/<path:path>', methods=['OPTIONS'])
    def options_handler(path):
        return jsonify({}), 200

    # ────────────────────────────────────────────────────────────
    # Status
    # ────────────────────────────────────────────────────────────
    @app.route('/status', methods=['GET'])
    def status():
        return jsonify({
            "node":       own_url,
            "height":     chain.height,
            "tip_hash":   chain.tip.hash,
            "difficulty": chain.difficulty,
            "peers":      peer_mgr.list(),
            "pending_tx": len(chain.pending_transactions),
        })

    # ────────────────────────────────────────────────────────────
    # Chain
    # ────────────────────────────────────────────────────────────
    @app.route('/chain', methods=['GET'])
    def get_chain():
        return jsonify({
            "length": len(chain.blocks),
            "blocks": [b.to_dict() for b in chain.blocks],
        })

    # ────────────────────────────────────────────────────────────
    # Peers
    # ────────────────────────────────────────────────────────────
    @app.route('/peers', methods=['GET'])
    def get_peers():
        return jsonify({"peers": peer_mgr.list()})

    @app.route('/peers/register', methods=['POST'])
    def register_peer():
        data = request.get_json() or {}
        peer_url = data.get("peer_url", "").strip()
        if not peer_url:
            return jsonify({"error": "peer_url required"}), 400
        added = peer_mgr.add(peer_url)
        return jsonify({"added": added, "peers": peer_mgr.list()})

    # ────────────────────────────────────────────────────────────
    # Wallet helpers
    # ────────────────────────────────────────────────────────────
    @app.route('/balance/<address>', methods=['GET'])
    def get_balance(address):
        return jsonify({
            "address": address,
            "balance": chain.balance(address),
        })

    @app.route('/nonce/<address>', methods=['GET'])
    def get_nonce(address):
        return jsonify({
            "address":    address,
            "next_nonce": chain.next_nonce(address),
        })

    # ────────────────────────────────────────────────────────────
    # Transactions
    # ────────────────────────────────────────────────────────────
    @app.route('/transactions/new', methods=['POST'])
    def new_transaction():
        data = request.get_json() or {}
        msg_id = data.pop("msg_id", str(uuid.uuid4()))

        # Dedup
        if bcast.already_seen(msg_id):
            return jsonify({"status": "already_seen"}), 200
        bcast._mark_seen(msg_id)

        try:
            tx = Transaction.from_dict(data)
        except Exception as e:
            return jsonify({"error": f"bad transaction data: {e}"}), 400

        ok, reason = chain.add_pending_transaction(tx)
        if not ok:
            return jsonify({"error": reason}), 400

        # Propagate to peers
        bcast.broadcast("/transactions/new", tx.to_dict(), msg_id=msg_id)

        return jsonify({"status": "accepted", "tx_id": tx.tx_id})

    @app.route('/transactions/pending', methods=['GET'])
    def pending_transactions():
        return jsonify({
            "count": len(chain.pending_transactions),
            "transactions": [tx.to_dict() for tx in chain.pending_transactions],
        })

    # ────────────────────────────────────────────────────────────
    # Blocks
    # ────────────────────────────────────────────────────────────
    @app.route('/blocks/new', methods=['POST'])
    def new_block():
        data = request.get_json() or {}
        msg_id = data.pop("msg_id", str(uuid.uuid4()))

        if bcast.already_seen(msg_id):
            return jsonify({"status": "already_seen"}), 200
        bcast._mark_seen(msg_id)

        try:
            block = Block.from_dict(data)
        except Exception as e:
            return jsonify({"error": f"bad block data: {e}"}), 400

        ok, reason = chain.add_block(block)
        if not ok:
            # If we're behind, try syncing
            if "index" in reason or "previous_hash" in reason:
                _sync_with_peers()
            return jsonify({"status": "rejected", "reason": reason}), 400

        # Propagate to peers
        bcast.broadcast("/blocks/new", data, msg_id=msg_id)

        return jsonify({"status": "accepted", "hash": block.hash, "index": block.index})

    # ────────────────────────────────────────────────────────────
    # Mining
    # ────────────────────────────────────────────────────────────
    @app.route('/mine', methods=['POST'])
    def mine():
        data         = request.get_json() or {}
        miner_address = data.get("miner_address", "0x0000000000000000000000000000000000000000")

        if not chain.pending_transactions:
            # Mine empty block anyway (with just coinbase)
            pass

        try:
            block = chain.mine_pending(miner_address)
        except ValueError as e:
            return jsonify({"error": str(e)}), 500

        # Broadcast mined block
        block_data = block.to_dict()
        msg_id     = str(uuid.uuid4())
        bcast._mark_seen(msg_id)
        bcast.broadcast("/blocks/new", block_data, msg_id=msg_id)

        return jsonify({
            "status":    "mined",
            "index":     block.index,
            "hash":      block.hash,
            "nonce":     block.header.nonce,
            "tx_count":  len(block.transactions),
            "miner":     miner_address,
        })

    # ────────────────────────────────────────────────────────────
    # Sync
    # ────────────────────────────────────────────────────────────
    def _sync_with_peers():
        for peer_url in peer_mgr.list():
            raw_blocks = bcast.fetch_chain(peer_url)
            if not raw_blocks:
                continue
            try:
                new_blocks = [Block.from_dict(b) for b in raw_blocks]
            except Exception:
                continue
            ok, reason = chain.replace_chain(new_blocks)
            if ok:
                logger.info(f"Replaced chain from {peer_url}")
                return True
        return False

    @app.route('/sync', methods=['POST'])
    def sync():
        replaced = _sync_with_peers()
        return jsonify({
            "status":  "replaced" if replaced else "kept",
            "height":  chain.height,
            "tip":     chain.tip.hash,
        })

    # ────────────────────────────────────────────────────────────
    # Wallet helpers (for frontend convenience)
    # ────────────────────────────────────────────────────────────
    @app.route('/wallet/new', methods=['GET'])
    def wallet_new():
        from ..crypto.keys import generate_keypair
        return jsonify(generate_keypair())

    @app.route('/wallet/sign_tx', methods=['POST'])
    def wallet_sign_tx():
        data = request.get_json() or {}
        try:
            tx = Transaction(
                sender     = data["sender"],
                recipient  = data["recipient"],
                amount     = int(data["amount"]),
                nonce      = int(data["nonce"]),
                public_key = data["public_key"],
            )
            tx.sign(data["private_key"])
            return jsonify({"transaction": tx.to_dict()})
        except Exception as e:
            return jsonify({"error": str(e)}), 400

    # ────────────────────────────────────────────────────────────
    # State
    # ────────────────────────────────────────────────────────────
    @app.route('/state', methods=['GET'])
    def get_state():
        return jsonify(chain.state.to_dict())

    # ────────────────────────────────────────────────────────────
    # Bootstrap peers on startup
    # ────────────────────────────────────────────────────────────
    if seed_peers:
        for sp in seed_peers:
            peer_mgr.add(sp)
            # Register ourselves with them (non-blocking)
            def _register(url=sp):
                import requests as _req, time
                time.sleep(1)
                try:
                    _req.post(f"{url}/peers/register",
                              json={"peer_url": own_url}, timeout=3)
                    # Pull their peer list
                    r = _req.get(f"{url}/peers", timeout=3)
                    if r.status_code == 200:
                        for p in r.json().get("peers", []):
                            peer_mgr.add(p)
                except Exception:
                    pass
            t = threading.Thread(target=_register, daemon=True)
            t.start()

    return app, chain, peer_mgr, bcast