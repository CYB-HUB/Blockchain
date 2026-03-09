"""
Blockchain state.

Maintains:
  - balances : address → int (coin balance)
  - nonces   : address → int (next expected nonce, for replay prevention)
"""
from typing import Dict
from .transaction import Transaction


class State:
    def __init__(self):
        self.balances: Dict[str, int] = {}
        self.nonces:   Dict[str, int] = {}  # next expected nonce

    # ──────────────────────────────────────────
    # Accessors
    # ──────────────────────────────────────────

    def balance(self, address: str) -> int:
        return self.balances.get(address, 0)

    def next_nonce(self, address: str) -> int:
        """Return the nonce a new transaction from `address` should carry."""
        return self.nonces.get(address, 0)

    # ──────────────────────────────────────────
    # Applying transactions
    # ──────────────────────────────────────────

    def apply_transaction(self, tx: Transaction) -> None:
        """
        Apply a validated transaction to the state.
        Caller must ensure the transaction is valid first.
        """
        if tx.sender != "COINBASE":
            self.balances[tx.sender] = self.balance(tx.sender) - tx.amount
            self.nonces[tx.sender]   = tx.nonce + 1

        self.balances[tx.recipient] = self.balance(tx.recipient) + tx.amount

    def can_apply(self, tx: Transaction) -> tuple:
        """
        Check whether a transaction can be applied without violating state.
        Returns (True, "") or (False, reason_str).
        """
        if tx.sender == "COINBASE":
            return True, ""

        expected_nonce = self.nonces.get(tx.sender, 0)
        if tx.nonce != expected_nonce:
            return False, (f"nonce mismatch: expected {expected_nonce}, "
                           f"got {tx.nonce}")

        if self.balance(tx.sender) < tx.amount:
            return False, (f"insufficient funds: balance={self.balance(tx.sender)}, "
                           f"amount={tx.amount}")

        return True, ""

    # ──────────────────────────────────────────
    # Serialisation
    # ──────────────────────────────────────────

    def to_dict(self) -> dict:
        return {
            "balances": dict(self.balances),
            "nonces":   dict(self.nonces),
        }

    @classmethod
    def from_dict(cls, d: dict) -> "State":
        s = cls()
        s.balances = {k: int(v) for k, v in d.get("balances", {}).items()}
        s.nonces   = {k: int(v) for k, v in d.get("nonces",   {}).items()}
        return s

    def copy(self) -> "State":
        s = State()
        s.balances = dict(self.balances)
        s.nonces   = dict(self.nonces)
        return s

    def __repr__(self):
        top = sorted(self.balances.items(), key=lambda x: -x[1])[:5]
        return f"State(accounts={len(self.balances)}, top={top})"