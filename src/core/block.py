"""
Block model with Proof-of-Work.

BlockHeader fields:
  index          - block height (0 for genesis)
  previous_hash  - hash of previous block header
  timestamp      - Unix float
  merkle_root    - Merkle root of transaction IDs
  nonce          - PoW nonce
  difficulty     - number of leading zero hex chars required
  miner          - miner address (receives coinbase reward)

Block fields:
  header         - BlockHeader instance
  transactions   - list of Transaction instances
  hash           - SHA-256 of the serialised header
"""
import time
from dataclasses import dataclass, field
from typing import List, Optional

from ..crypto.hashing import sha256, hash_dict, merkle_root
from .transaction import Transaction


GENESIS_HASH = "0" * 64  # sentinel for the genesis block's previous_hash
DEFAULT_DIFFICULTY = 3    # 3 leading zero hex chars  (e.g. "000...")
COINBASE_REWARD = 50


@dataclass
class BlockHeader:
    index:         int
    previous_hash: str
    timestamp:     float
    merkle_root_:  str       # trailing underscore avoids clash with the function name
    nonce:         int
    difficulty:    int
    miner:         str = ""

    def to_dict(self) -> dict:
        return {
            "index":         self.index,
            "previous_hash": self.previous_hash,
            "timestamp":     self.timestamp,
            "merkle_root":   self.merkle_root_,
            "nonce":         self.nonce,
            "difficulty":    self.difficulty,
            "miner":         self.miner,
        }

    def compute_hash(self) -> str:
        """SHA-256 of the canonical header dict."""
        return hash_dict(self.to_dict())

    @classmethod
    def from_dict(cls, d: dict) -> "BlockHeader":
        return cls(
            index         = int(d["index"]),
            previous_hash = d["previous_hash"],
            timestamp     = float(d["timestamp"]),
            merkle_root_  = d["merkle_root"],
            nonce         = int(d["nonce"]),
            difficulty    = int(d.get("difficulty", DEFAULT_DIFFICULTY)),
            miner         = d.get("miner", ""),
        )


@dataclass
class Block:
    header:       BlockHeader
    transactions: List[Transaction] = field(default_factory=list)
    hash:         str = ""          # set after mining / receipt

    # ──────────────────────────────────────────
    # Properties
    # ──────────────────────────────────────────

    @property
    def index(self) -> int:
        return self.header.index

    @property
    def previous_hash(self) -> str:
        return self.header.previous_hash

    # ──────────────────────────────────────────
    # PoW mining
    # ──────────────────────────────────────────

    def mine(self) -> None:
        """
        Increment nonce until hash has `difficulty` leading zero hex chars.
        Updates self.hash and self.header.nonce in-place.
        """
        target = "0" * self.header.difficulty
        self.header.nonce = 0
        while True:
            candidate = self.header.compute_hash()
            if candidate.startswith(target):
                self.hash = candidate
                return
            self.header.nonce += 1

    def verify_pow(self) -> bool:
        """Check that stored hash satisfies the PoW target."""
        target = "0" * self.header.difficulty
        computed = self.header.compute_hash()
        return computed == self.hash and computed.startswith(target)

    # ──────────────────────────────────────────
    # Serialisation
    # ──────────────────────────────────────────

    def to_dict(self) -> dict:
        return {
            "hash":   self.hash,
            "header": self.header.to_dict(),
            "transactions": [tx.to_dict() for tx in self.transactions],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Block":
        header = BlockHeader.from_dict(d["header"])
        txs    = [Transaction.from_dict(t) for t in d.get("transactions", [])]
        block  = cls(header=header, transactions=txs, hash=d.get("hash", ""))
        return block

    # ──────────────────────────────────────────
    # Factory helpers
    # ──────────────────────────────────────────

    @classmethod
    def create(
        cls,
        index:         int,
        previous_hash: str,
        transactions:  List[Transaction],
        miner:         str = "",
        difficulty:    int = DEFAULT_DIFFICULTY,
    ) -> "Block":
        """
        Build a new Block (not yet mined).
        Prepends a coinbase transaction for the miner.
        """
        # Coinbase reward
        coinbase_tx = Transaction.coinbase(miner, COINBASE_REWARD)
        all_txs = [coinbase_tx] + list(transactions)

        tx_ids = [tx.tx_id for tx in all_txs]
        mr = merkle_root(tx_ids)

        header = BlockHeader(
            index         = index,
            previous_hash = previous_hash,
            timestamp     = time.time(),
            merkle_root_  = mr,
            nonce         = 0,
            difficulty    = difficulty,
            miner         = miner,
        )
        return cls(header=header, transactions=all_txs)

    @classmethod
    def genesis(cls, miner: str = "GENESIS", difficulty: int = DEFAULT_DIFFICULTY) -> "Block":
        """Create and mine the genesis block."""
        coinbase_tx = Transaction.coinbase(miner, 0)
        tx_ids = [coinbase_tx.tx_id]
        mr = merkle_root(tx_ids)

        header = BlockHeader(
            index         = 0,
            previous_hash = GENESIS_HASH,
            timestamp     = 0.0,   # deterministic genesis
            merkle_root_  = mr,
            nonce         = 0,
            difficulty    = difficulty,
            miner         = miner,
        )
        block = cls(header=header, transactions=[coinbase_tx])
        block.mine()
        return block

    def __repr__(self):
        return (f"Block(index={self.index}, hash={self.hash[:12]}…, "
                f"txs={len(self.transactions)}, nonce={self.header.nonce})")