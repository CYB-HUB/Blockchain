#!/usr/bin/env python3
"""
wallet_cli.py — Command-line wallet tool.

Commands:
    python wallet_cli.py new                              # Generate new wallet
    python wallet_cli.py balance <address> [--node URL]
    python wallet_cli.py send --from-key <hex> --to <addr> --amount <int> [--node URL]
    python wallet_cli.py mine --address <addr> [--node URL]
"""
import argparse
import json
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

import requests

from src.crypto.keys import generate_keypair, private_key_to_public_key, derive_address
from src.core.transaction import Transaction

DEFAULT_NODE = "http://127.0.0.1:5000"


def cmd_new(args):
    kp = generate_keypair()
    print("=== New Wallet ===")
    print(f"Address    : {kp['address']}")
    print(f"Public Key : {kp['public_key']}")
    print(f"Private Key: {kp['private_key']}")
    print("\n⚠  Keep your private key secret. Save it somewhere safe.")
    # Optionally save to file
    if args.save:
        path = args.save
        with open(path, 'w') as f:
            json.dump(kp, f, indent=2)
        print(f"Saved to {path}")


def cmd_balance(args):
    node = args.node or DEFAULT_NODE
    try:
        r = requests.get(f"{node}/balance/{args.address}", timeout=5)
        data = r.json()
        print(f"Balance of {args.address}: {data['balance']} coins")
    except Exception as e:
        print(f"Error: {e}")


def cmd_send(args):
    node = args.node or DEFAULT_NODE

    priv_hex = args.from_key
    pub_hex  = private_key_to_public_key(priv_hex)
    sender   = derive_address(pub_hex)

    # Fetch nonce from node
    try:
        r = requests.get(f"{node}/nonce/{sender}", timeout=5)
        nonce = r.json()["next_nonce"]
    except Exception as e:
        print(f"Failed to fetch nonce: {e}")
        return

    tx = Transaction(
        sender     = sender,
        recipient  = args.to,
        amount     = args.amount,
        nonce      = nonce,
        public_key = pub_hex,
    )
    tx.sign(priv_hex)

    print(f"Sending {args.amount} coins")
    print(f"  From : {sender}")
    print(f"  To   : {args.to}")
    print(f"  Nonce: {nonce}")
    print(f"  TX ID: {tx.tx_id}")

    try:
        r = requests.post(f"{node}/transactions/new",
                          json=tx.to_dict(), timeout=5)
        print(f"Response: {r.json()}")
    except Exception as e:
        print(f"Error: {e}")


def cmd_mine(args):
    node    = args.node or DEFAULT_NODE
    address = args.address
    try:
        r = requests.post(f"{node}/mine",
                          json={"miner_address": address}, timeout=60)
        data = r.json()
        print(f"Block mined!")
        print(f"  Index : {data.get('index')}")
        print(f"  Hash  : {data.get('hash')}")
        print(f"  Nonce : {data.get('nonce')}")
        print(f"  TXs   : {data.get('tx_count')}")
    except Exception as e:
        print(f"Error: {e}")


def cmd_status(args):
    node = args.node or DEFAULT_NODE
    try:
        r = requests.get(f"{node}/status", timeout=5)
        data = r.json()
        print(json.dumps(data, indent=2))
    except Exception as e:
        print(f"Error: {e}")


def main():
    parser = argparse.ArgumentParser(description="Blockchain Wallet CLI")
    parser.add_argument("--node", default=DEFAULT_NODE, help="Node URL")
    sub = parser.add_subparsers(dest="command")

    # new
    p_new = sub.add_parser("new", help="Generate new wallet")
    p_new.add_argument("--save", default="", help="Save wallet to file")

    # balance
    p_bal = sub.add_parser("balance", help="Check balance")
    p_bal.add_argument("address")

    # send
    p_send = sub.add_parser("send", help="Send coins")
    p_send.add_argument("--from-key", required=True, dest="from_key")
    p_send.add_argument("--to",       required=True)
    p_send.add_argument("--amount",   required=True, type=int)

    # mine
    p_mine = sub.add_parser("mine", help="Mine pending transactions")
    p_mine.add_argument("--address", required=True)

    # status
    sub.add_parser("status", help="Node status")

    args = parser.parse_args()

    dispatch = {
        "new":     cmd_new,
        "balance": cmd_balance,
        "send":    cmd_send,
        "mine":    cmd_mine,
        "status":  cmd_status,
    }

    if args.command in dispatch:
        dispatch[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()