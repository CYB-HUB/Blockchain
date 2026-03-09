#!/usr/bin/env python3
"""
node_runner.py — Start a blockchain node.

Usage:
    python node_runner.py --port 5000
    python node_runner.py --port 5001 --peers http://127.0.0.1:5000
    python node_runner.py --port 5002 --peers http://127.0.0.1:5000 http://127.0.0.1:5001
"""
import argparse
import logging
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from src.p2p.node import make_app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


def main():
    parser = argparse.ArgumentParser(description="Start a blockchain node")
    parser.add_argument("--port",       type=int, default=5000, help="HTTP port")
    parser.add_argument("--difficulty", type=int, default=2,    help="PoW difficulty (leading zeros)")
    parser.add_argument("--peers",      nargs="*", default=[],  help="Seed peer URLs")
    args = parser.parse_args()

    print(f"Starting node on port {args.port} (difficulty={args.difficulty})")
    if args.peers:
        print(f"Connecting to peers: {args.peers}")

    app, chain, peer_mgr, bcast = make_app(
        port       = args.port,
        difficulty = args.difficulty,
        seed_peers = args.peers,
    )

    app.run(host="0.0.0.0", port=args.port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()