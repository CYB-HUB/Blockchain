"""
Transaction model.

A transaction transfers coins from one address to another.
Fields:
  tx_id      - SHA-256 hash of the canonical transaction body
  sender     - 0x-prefixed address
  recipient  - 0x-prefixed address
  amount     - positive integer (smallest unit)
  nonce      - monotonically increasing integer per sender (replay prevention)
  public_key - sender's public key (needed for signature verification at node)
  signature  - ECDSA signature over the tx body (sender, recipient, amount, nonce)
  timestamp  - Unix timestamp (float)
"""
import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Optional

from ..crypto.hashing import hash_dict
from ..crypto.signatures import sign_dict, verify_dict
from ..crypto.keys import derive_address


@dataclass
class Transaction:
    sender:     str          # "0x..." or "COINBASE"
    recipient:  str          # "0x..."
    amount:     int
    nonce:      int
    public_key: str          # hex uncompressed pubkey (empty for coinbase)
    timestamp:  float = field(default_factory=time.time)
    signature:  str   = ""   # filled after signing
    tx_id:      str   = ""   # filled after signing / creation

    # ──────────────────────────────────────────
    # Body (the part that gets signed / hashed)
    # ──────────────────────────────────────────

    def _body(self) -> dict:
        """Canonical dict that is signed and hashed."""
        return {
            "sender":     self.sender,
            "recipient":  self.recipient,
            "amount":     self.amount,
            "nonce":      self.nonce,
            "public_key": self.public_key,
            "timestamp":  self.timestamp,
        }

    def compute_id(self) -> str:
        """Compute tx_id from body + signature."""
        d = self._body()
        d["signature"] = self.signature
        return hash_dict(d)

    # ──────────────────────────────────────────
    # Sign / verify
    # ──────────────────────────────────────────

    def sign(self, private_key_hex: str) -> None:
        """Sign this transaction. Sets self.signature and self.tx_id."""
        self.signature = sign_dict(private_key_hex, self._body())
        self.tx_id = self.compute_id()

    def verify_signature(self) -> bool:
        """Verify the ECDSA signature."""
        if self.sender == "COINBASE":
            return True
        if not self.signature or not self.public_key:
            return False
        # Check public_key matches sender address
        if derive_address(self.public_key) != self.sender:
            return False
        return verify_dict(self.public_key, self._body(), self.signature)

    # ──────────────────────────────────────────
    # Serialisation
    # ──────────────────────────────────────────

    def to_dict(self) -> dict:
        return {
            "tx_id":      self.tx_id,
            "sender":     self.sender,
            "recipient":  self.recipient,
            "amount":     self.amount,
            "nonce":      self.nonce,
            "public_key": self.public_key,
            "timestamp":  self.timestamp,
            "signature":  self.signature,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Transaction":
        tx = cls(
            sender     = d["sender"],
            recipient  = d["recipient"],
            amount     = int(d["amount"]),
            nonce      = int(d["nonce"]),
            public_key = d.get("public_key", ""),
            timestamp  = float(d.get("timestamp", time.time())),
            signature  = d.get("signature", ""),
        )
        tx.tx_id = d.get("tx_id", tx.compute_id())
        return tx

    @classmethod
    def coinbase(cls, recipient: str, amount: int = 50) -> "Transaction":
        """Create a coinbase reward transaction (no signature required)."""
        tx = cls(
            sender     = "COINBASE",
            recipient  = recipient,
            amount     = amount,
            nonce      = 0,
            public_key = "",
            timestamp  = time.time(),
            signature  = "COINBASE",
        )
        tx.tx_id = tx.compute_id()
        return tx

    def __repr__(self):
        return (f"Transaction(id={self.tx_id[:8]}…, "
                f"{self.sender[:10]}…→{self.recipient[:10]}…, "
                f"amount={self.amount}, nonce={self.nonce})")