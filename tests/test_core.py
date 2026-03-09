"""tests/test_core.py — Unit tests for core module."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import unittest
import time

from src.crypto.keys import generate_keypair
from src.core.transaction import Transaction
from src.core.block import Block, GENESIS_HASH, DEFAULT_DIFFICULTY
from src.core.chain import Blockchain
from src.core.state import State
from src.core.validation import (
    validate_transaction, validate_block, validate_genesis, validate_chain
)


# ──────────────────────────────────────────────────────────────────
class TestTransaction(unittest.TestCase):

    def setUp(self):
        self.alice = generate_keypair()
        self.bob   = generate_keypair()

    def _make_tx(self, amount=10, nonce=0):
        tx = Transaction(
            sender     = self.alice["address"],
            recipient  = self.bob["address"],
            amount     = amount,
            nonce      = nonce,
            public_key = self.alice["public_key"],
        )
        tx.sign(self.alice["private_key"])
        return tx

    def test_sign_and_verify(self):
        tx = self._make_tx()
        self.assertTrue(tx.verify_signature())

    def test_tx_id_computed(self):
        tx = self._make_tx()
        self.assertEqual(len(tx.tx_id), 64)

    def test_different_nonce_different_id(self):
        tx1 = self._make_tx(nonce=0)
        tx2 = self._make_tx(nonce=1)
        self.assertNotEqual(tx1.tx_id, tx2.tx_id)

    def test_coinbase_no_signature_needed(self):
        tx = Transaction.coinbase(self.alice["address"], 50)
        self.assertTrue(tx.verify_signature())
        self.assertEqual(tx.sender, "COINBASE")

    def test_serialization_round_trip(self):
        tx = self._make_tx()
        d  = tx.to_dict()
        tx2 = Transaction.from_dict(d)
        self.assertEqual(tx.tx_id, tx2.tx_id)
        self.assertEqual(tx.amount, tx2.amount)
        self.assertEqual(tx.signature, tx2.signature)
        self.assertTrue(tx2.verify_signature())

    def test_replay_prevention_different_nonce(self):
        tx0 = self._make_tx(nonce=0)
        tx1 = self._make_tx(nonce=1)
        self.assertNotEqual(tx0.signature, tx1.signature)

    def test_address_pubkey_mismatch_rejected(self):
        eve = generate_keypair()
        # Tx with alice's address but eve's public key
        tx = Transaction(
            sender     = self.alice["address"],
            recipient  = self.bob["address"],
            amount     = 10,
            nonce      = 0,
            public_key = eve["public_key"],   # wrong!
        )
        tx.sign(eve["private_key"])
        self.assertFalse(tx.verify_signature())


# ──────────────────────────────────────────────────────────────────
class TestBlock(unittest.TestCase):

    def test_genesis_creation(self):
        g = Block.genesis(difficulty=1)
        self.assertEqual(g.index, 0)
        self.assertEqual(g.previous_hash, GENESIS_HASH)
        self.assertTrue(g.hash.startswith("0" * 1))

    def test_genesis_pow_valid(self):
        g = Block.genesis(difficulty=1)
        self.assertTrue(g.verify_pow())

    def test_pow_tamper_detected(self):
        g = Block.genesis(difficulty=2)
        g.hash = "aaaa" + g.hash[4:]  # corrupt hash
        self.assertFalse(g.verify_pow())

    def test_block_create_and_mine(self):
        g = Block.genesis(difficulty=1)
        b = Block.create(index=1, previous_hash=g.hash,
                         transactions=[], miner="0xabc", difficulty=1)
        b.mine()
        self.assertTrue(b.verify_pow())
        self.assertEqual(b.index, 1)
        self.assertEqual(b.previous_hash, g.hash)

    def test_coinbase_auto_added(self):
        g = Block.genesis(difficulty=1)
        b = Block.create(index=1, previous_hash=g.hash,
                         transactions=[], miner="0xminer", difficulty=1)
        # Should have exactly the coinbase transaction
        self.assertEqual(len(b.transactions), 1)
        self.assertEqual(b.transactions[0].sender, "COINBASE")
        self.assertEqual(b.transactions[0].recipient, "0xminer")

    def test_block_serialization(self):
        g = Block.genesis(difficulty=1)
        d = g.to_dict()
        g2 = Block.from_dict(d)
        self.assertEqual(g.hash, g2.hash)
        self.assertEqual(g.index, g2.index)
        self.assertEqual(len(g.transactions), len(g2.transactions))


# ──────────────────────────────────────────────────────────────────
class TestState(unittest.TestCase):

    def setUp(self):
        self.kp = generate_keypair()
        self.addr = self.kp["address"]

    def test_initial_balance_zero(self):
        s = State()
        self.assertEqual(s.balance(self.addr), 0)

    def test_apply_coinbase(self):
        s = State()
        tx = Transaction.coinbase(self.addr, 100)
        s.apply_transaction(tx)
        self.assertEqual(s.balance(self.addr), 100)

    def test_insufficient_funds(self):
        s = State()
        # Balance = 0
        kp2 = generate_keypair()
        tx = Transaction(
            sender     = self.addr,
            recipient  = kp2["address"],
            amount     = 10,
            nonce      = 0,
            public_key = self.kp["public_key"],
        )
        ok, _ = s.can_apply(tx)
        self.assertFalse(ok)

    def test_nonce_tracking(self):
        s = State()
        self.assertEqual(s.next_nonce(self.addr), 0)
        tx = Transaction.coinbase(self.addr, 50)
        s.apply_transaction(tx)
        # Coinbase doesn't change nonce of recipient
        self.assertEqual(s.next_nonce(self.addr), 0)

    def test_state_copy_independent(self):
        s = State()
        tx = Transaction.coinbase(self.addr, 100)
        s.apply_transaction(tx)
        s2 = s.copy()
        # Modify s2, s should be unchanged
        s2.balances[self.addr] = 9999
        self.assertEqual(s.balance(self.addr), 100)


# ──────────────────────────────────────────────────────────────────
class TestBlockchain(unittest.TestCase):

    def setUp(self):
        self.chain = Blockchain(difficulty=1)
        self.alice = generate_keypair()
        self.bob   = generate_keypair()

    def test_genesis_exists(self):
        self.assertEqual(self.chain.height, 0)
        self.assertEqual(self.chain.tip.index, 0)

    def test_mine_empty_block(self):
        b = self.chain.mine_pending(self.alice["address"])
        self.assertEqual(self.chain.height, 1)
        self.assertTrue(b.verify_pow())

    def test_coinbase_reward(self):
        self.chain.mine_pending(self.alice["address"])
        # After mining, alice gets coinbase reward (50)
        self.assertEqual(self.chain.balance(self.alice["address"]), 50)

    def test_pending_transaction(self):
        # Fund alice first
        self.chain.mine_pending(self.alice["address"])

        tx = Transaction(
            sender     = self.alice["address"],
            recipient  = self.bob["address"],
            amount     = 20,
            nonce      = self.chain.next_nonce(self.alice["address"]),
            public_key = self.alice["public_key"],
        )
        tx.sign(self.alice["private_key"])

        ok, _ = self.chain.add_pending_transaction(tx)
        self.assertTrue(ok)
        self.assertEqual(len(self.chain.pending_transactions), 1)

        self.chain.mine_pending(self.alice["address"])
        self.assertEqual(self.chain.balance(self.bob["address"]), 20)

    def test_duplicate_tx_rejected(self):
        self.chain.mine_pending(self.alice["address"])
        tx = Transaction(
            sender     = self.alice["address"],
            recipient  = self.bob["address"],
            amount     = 5,
            nonce      = self.chain.next_nonce(self.alice["address"]),
            public_key = self.alice["public_key"],
        )
        tx.sign(self.alice["private_key"])
        ok1, _ = self.chain.add_pending_transaction(tx)
        ok2, _ = self.chain.add_pending_transaction(tx)
        self.assertTrue(ok1)
        self.assertFalse(ok2)

    def test_chain_validation(self):
        self.chain.mine_pending(self.alice["address"])
        self.chain.mine_pending(self.bob["address"])
        ok, reason = validate_chain(self.chain.blocks)
        self.assertTrue(ok, reason)

    def test_longer_chain_replaces(self):
        chain2 = Blockchain(difficulty=1)
        # Mine more blocks on chain2
        for _ in range(3):
            chain2.mine_pending(self.alice["address"])

        ok, _ = self.chain.replace_chain(chain2.blocks)
        self.assertTrue(ok)
        self.assertEqual(self.chain.height, chain2.height)

    def test_shorter_chain_rejected(self):
        self.chain.mine_pending(self.alice["address"])
        self.chain.mine_pending(self.alice["address"])

        shorter = Blockchain(difficulty=1)
        ok, reason = self.chain.replace_chain(shorter.blocks)
        self.assertFalse(ok)

    def test_invalid_chain_rejected(self):
        chain2 = Blockchain(difficulty=1)
        for _ in range(3):
            chain2.mine_pending(self.alice["address"])

        # Tamper block 1
        chain2.blocks[1].hash = "0" * 64
        ok, _ = self.chain.replace_chain(chain2.blocks)
        self.assertFalse(ok)


# ──────────────────────────────────────────────────────────────────
class TestValidation(unittest.TestCase):

    def setUp(self):
        self.alice = generate_keypair()
        self.bob   = generate_keypair()
        self.state = State()
        # Fund alice
        fund_tx = Transaction.coinbase(self.alice["address"], 100)
        self.state.apply_transaction(fund_tx)

    def test_valid_transaction(self):
        tx = Transaction(
            sender     = self.alice["address"],
            recipient  = self.bob["address"],
            amount     = 30,
            nonce      = 0,
            public_key = self.alice["public_key"],
        )
        tx.sign(self.alice["private_key"])
        ok, _ = validate_transaction(tx, self.state)
        self.assertTrue(ok)

    def test_invalid_signature(self):
        tx = Transaction(
            sender     = self.alice["address"],
            recipient  = self.bob["address"],
            amount     = 30,
            nonce      = 0,
            public_key = self.alice["public_key"],
        )
        tx.sign(self.alice["private_key"])
        tx.signature = "badbadbadbad"  # corrupt
        ok, _ = validate_transaction(tx, self.state)
        self.assertFalse(ok)

    def test_wrong_nonce(self):
        tx = Transaction(
            sender     = self.alice["address"],
            recipient  = self.bob["address"],
            amount     = 10,
            nonce      = 5,  # wrong
            public_key = self.alice["public_key"],
        )
        tx.sign(self.alice["private_key"])
        ok, reason = validate_transaction(tx, self.state)
        self.assertFalse(ok)
        self.assertIn("nonce", reason)

    def test_insufficient_funds(self):
        tx = Transaction(
            sender     = self.alice["address"],
            recipient  = self.bob["address"],
            amount     = 999,
            nonce      = 0,
            public_key = self.alice["public_key"],
        )
        tx.sign(self.alice["private_key"])
        ok, reason = validate_transaction(tx, self.state)
        self.assertFalse(ok)
        self.assertIn("insufficient", reason)


if __name__ == "__main__":
    unittest.main(verbosity=2)