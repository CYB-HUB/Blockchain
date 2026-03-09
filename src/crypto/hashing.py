"""
Hashing utilities for the blockchain.
Uses SHA-256 for all hashing operations.
"""
import hashlib
import json
from typing import List


def sha256(data: bytes) -> str:
    """Compute SHA-256 hash, return hex string."""
    return hashlib.sha256(data).hexdigest()


def double_sha256(data: bytes) -> str:
    """Compute SHA-256(SHA-256(data)), return hex string."""
    first = hashlib.sha256(data).digest()
    return hashlib.sha256(first).hexdigest()


def hash_dict(d: dict) -> str:
    """
    Hash a dictionary deterministically.
    Sorts keys to ensure consistent ordering.
    """
    serialized = json.dumps(d, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return sha256(serialized)


def hash_string(s: str) -> str:
    """Hash a UTF-8 string."""
    return sha256(s.encode('utf-8'))


def merkle_root(hashes: List[str]) -> str:
    """
    Compute a simplified Merkle root from a list of hex-string hashes.
    
    - Empty list  → hash of empty string
    - Single item → that hash itself
    - Even/odd    → pairs are concatenated and hashed; odd node is duplicated
    """
    if not hashes:
        return sha256(b'')

    current = list(hashes)

    while len(current) > 1:
        # Duplicate last element if odd count
        if len(current) % 2 == 1:
            current.append(current[-1])

        next_level = []
        for i in range(0, len(current), 2):
            combined = (current[i] + current[i + 1]).encode('utf-8')
            next_level.append(sha256(combined))
        current = next_level

    return current[0]