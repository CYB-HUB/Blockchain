"""
Blockchain — ordered list of blocks with state management.

Chain selection rule: longest valid chain wins (Nakamoto consensus simplified).
"""
import threading
from typing import List, Optional, Dict

from .block import Block, DEFAULT_DIFFICULTY
from .transaction import Transaction
from .state import State
from .validation import validate_block, validate_genesis, validate_chain


class Blockchain:
    def __init__(self, difficulty: int = DEFAULT_DIFFICULTY):
        self.difficulty = difficulty
        self.blocks: List[Block] = []
        self.state  = State()
        self.pending_transactions: List[Transaction] = []
        self._lock  = threading.Lock()

        # Initialize with genesis
        genesis = Block.genesis(difficulty=self.difficulty)
        self._append_block(genesis)

    # ──────────────────────────────────────────
    # Internal
    # ──────────────────────────────────────────

    def _append_block(self, block: Block) -> None:
        """Append a block and apply its transactions to state."""
        self.blocks.append(block)
        for tx in block.transactions:
            self.state.apply_transaction(tx)

    # ──────────────────────────────────────────
    # Accessors
    # ──────────────────────────────────────────

    @property
    def height(self) -> int:
        return len(self.blocks) - 1

    @property
    def tip(self) -> Block:
        return self.blocks[-1]

    def get_block(self, index: int) -> Optional[Block]:
        if 0 <= index < len(self.blocks):
            return self.blocks[index]
        return None

    def get_block_by_hash(self, h: str) -> Optional[Block]:
        for b in reversed(self.blocks):
            if b.hash == h:
                return b
        return None

    def balance(self, address: str) -> int:
        return self.state.balance(address)

    def next_nonce(self, address: str) -> int:
        return self.state.next_nonce(address)

    # ──────────────────────────────────────────
    # Transaction mempool
    # ──────────────────────────────────────────

    def add_pending_transaction(self, tx: Transaction) -> tuple:
        """
        Add a transaction to the mempool after validating signature.
        Returns (True, "") or (False, reason).
        """
        with self._lock:
            # Dedup
            if any(t.tx_id == tx.tx_id for t in self.pending_transactions):
                return False, "duplicate tx"
            if not tx.verify_signature():
                return False, "invalid signature"
            if tx.amount <= 0:
                return False, "amount must be positive"
            self.pending_transactions.append(tx)
            return True, ""

    def pop_pending_transactions(self) -> List[Transaction]:
        """Drain the mempool."""
        with self._lock:
            txs = list(self.pending_transactions)
            self.pending_transactions.clear()
            return txs

    # ──────────────────────────────────────────
    # Block mining
    # ──────────────────────────────────────────

    def mine_pending(self, miner_address: str) -> Block:
        """
        Package pending transactions into a new block, mine it, and append.
        Returns the newly mined block.
        """
        with self._lock:
            txs = list(self.pending_transactions)
            self.pending_transactions.clear()

        block = Block.create(
            index         = self.height + 1,
            previous_hash = self.tip.hash,
            transactions  = txs,
            miner         = miner_address,
            difficulty    = self.difficulty,
        )
        block.mine()

        with self._lock:
            ok, reason = validate_block(block, self.tip, self.state)
            if not ok:
                raise ValueError(f"Mined block failed validation: {reason}")
            self._append_block(block)

        return block

    # ──────────────────────────────────────────
    # Receiving blocks from peers
    # ──────────────────────────────────────────

    def add_block(self, block: Block) -> tuple:
        """
        Add an externally received block.
        Returns (True, "") or (False, reason).
        """
        with self._lock:
            # Already have it?
            if any(b.hash == block.hash for b in self.blocks):
                return False, "already have this block"

            ok, reason = validate_block(block, self.tip, self.state)
            if not ok:
                return False, reason

            self._append_block(block)
            return True, ""

    # ──────────────────────────────────────────
    # Chain replacement (longest chain rule)
    # ──────────────────────────────────────────

    def replace_chain(self, new_blocks: List[Block]) -> tuple:
        """
        Replace the current chain if new_blocks is longer and valid.
        Returns (True, "") or (False, reason).
        """
        if len(new_blocks) <= len(self.blocks):
            return False, "incoming chain not longer"

        ok, reason = validate_chain(new_blocks)
        if not ok:
            return False, f"incoming chain invalid: {reason}"

        with self._lock:
            self.blocks = []
            self.state  = State()
            for b in new_blocks:
                self._append_block(b)

        return True, ""

    # ──────────────────────────────────────────
    # Serialisation
    # ──────────────────────────────────────────

    def to_dict(self) -> dict:
        return {
            "height":    self.height,
            "blocks":    [b.to_dict() for b in self.blocks],
            "state":     self.state.to_dict(),
            "pending":   [t.to_dict() for t in self.pending_transactions],
        }

    def __repr__(self):
        return (f"Blockchain(height={self.height}, "
                f"tip={self.tip.hash[:12]}…, "
                f"difficulty={self.difficulty})")