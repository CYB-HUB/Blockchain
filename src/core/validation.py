"""
Validation rules for transactions, blocks, and the chain.
"""
from typing import List, Tuple

from ..crypto.hashing import merkle_root
from .transaction import Transaction
from .block import Block, GENESIS_HASH
from .state import State


# ──────────────────────────────────────────────────────────────────
# Transaction validation
# ──────────────────────────────────────────────────────────────────

def validate_transaction(tx: Transaction, state: State) -> Tuple[bool, str]:
    """
    Full transaction validation:
      1. tx_id integrity
      2. signature
      3. state (balance, nonce)
    """
    if tx.sender == "COINBASE":
        return True, ""

    # 1. tx_id
    expected_id = tx.compute_id()
    if tx.tx_id != expected_id:
        return False, f"tx_id mismatch: {tx.tx_id} != {expected_id}"

    # 2. Signature
    if not tx.verify_signature():
        return False, "invalid signature"

    # 3. Amount positive
    if tx.amount <= 0:
        return False, "amount must be positive"

    # 4. State checks
    ok, reason = state.can_apply(tx)
    if not ok:
        return False, reason

    return True, ""


# ──────────────────────────────────────────────────────────────────
# Block validation
# ──────────────────────────────────────────────────────────────────

def validate_block(block: Block, previous_block: Block, state: State) -> Tuple[bool, str]:
    """
    Full block validation:
      1. Index continuity
      2. Previous-hash linkage
      3. PoW target
      4. Merkle root
      5. All transactions valid (applied sequentially)
    """
    # 1. Index
    if block.index != previous_block.index + 1:
        return False, (f"index gap: expected {previous_block.index+1}, "
                       f"got {block.index}")

    # 2. Previous hash
    if block.previous_hash != previous_block.hash:
        return False, (f"previous_hash mismatch: "
                       f"expected {previous_block.hash[:12]}…, "
                       f"got {block.previous_hash[:12]}…")

    # 3. PoW
    if not block.verify_pow():
        return False, "proof-of-work invalid"

    # 4. Merkle root
    tx_ids = [tx.tx_id for tx in block.transactions]
    expected_mr = merkle_root(tx_ids)
    if block.header.merkle_root_ != expected_mr:
        return False, f"merkle root mismatch"

    # 5. Transactions — use a copy of state to validate sequentially
    temp_state = state.copy()
    for i, tx in enumerate(block.transactions):
        ok, reason = validate_transaction(tx, temp_state)
        if not ok:
            return False, f"tx[{i}] ({tx.tx_id[:8]}…) invalid: {reason}"
        temp_state.apply_transaction(tx)

    return True, ""


def validate_genesis(block: Block) -> Tuple[bool, str]:
    """Validate the genesis block."""
    if block.index != 0:
        return False, "genesis must have index 0"
    if block.previous_hash != GENESIS_HASH:
        return False, "genesis previous_hash must be all zeros"
    if not block.verify_pow():
        return False, "genesis PoW invalid"
    return True, ""


# ──────────────────────────────────────────────────────────────────
# Chain validation
# ──────────────────────────────────────────────────────────────────

def validate_chain(blocks: List[Block]) -> Tuple[bool, str]:
    """
    Validate an ordered list of blocks from genesis to tip.
    Rebuilds state from scratch.
    """
    if not blocks:
        return False, "empty chain"

    ok, reason = validate_genesis(blocks[0])
    if not ok:
        return False, f"genesis invalid: {reason}"

    state = State()
    # Apply genesis transactions
    for tx in blocks[0].transactions:
        state.apply_transaction(tx)

    for i in range(1, len(blocks)):
        ok, reason = validate_block(blocks[i], blocks[i - 1], state)
        if not ok:
            return False, f"block[{i}] invalid: {reason}"
        for tx in blocks[i].transactions:
            state.apply_transaction(tx)

    return True, ""