"""
Wallet key management.

Uses SECP256K1 (same curve as Bitcoin/Ethereum) via the `cryptography` library.
Key formats:
  - Private key : 32-byte big-endian integer, stored as hex string
  - Public key  : uncompressed 65-byte SEC format (04 || x || y), hex string
  - Address     : "0x" + last 20 bytes of SHA-256(public_key_bytes), hex
"""
import hashlib
import os

from cryptography.hazmat.primitives.asymmetric.ec import (
    SECP256K1,
    EllipticCurvePrivateKey,
    EllipticCurvePublicKey,
    generate_private_key,
    ECDH,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
    PrivateFormat,
    NoEncryption,
)
from cryptography.hazmat.backends import default_backend


# ──────────────────────────────────────────────
# Internal helpers
# ──────────────────────────────────────────────

def _load_private_key(private_hex: str) -> EllipticCurvePrivateKey:
    """Load an EC private key from a hex-encoded 32-byte integer."""
    from cryptography.hazmat.primitives.asymmetric.ec import (
        EllipticCurvePrivateNumbers,
        EllipticCurvePublicNumbers,
        SECP256K1,
    )
    from cryptography.hazmat.primitives.asymmetric.utils import (
        decode_dss_signature,
        encode_dss_signature,
    )
    private_int = int(private_hex, 16)
    # Derive public key from private scalar (simplified via serialization round-trip)
    # Use cryptography's built-in method
    from cryptography.hazmat.primitives.asymmetric.ec import derive_private_key
    return derive_private_key(private_int, SECP256K1(), default_backend())


def _public_key_bytes(public_key: EllipticCurvePublicKey) -> bytes:
    """Return uncompressed SEC-encoded public key (65 bytes: 04 || x || y)."""
    return public_key.public_bytes(
        encoding=Encoding.X962,
        format=PublicFormat.UncompressedPoint,
    )


# ──────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────

def generate_keypair() -> dict:
    """
    Generate a new SECP256K1 key pair.
    
    Returns:
        {
            "private_key": <64-char hex>,
            "public_key":  <130-char hex>,
            "address":     <42-char hex starting with 0x>
        }
    """
    priv_key = generate_private_key(SECP256K1(), default_backend())
    # Get private key integer value
    priv_int = priv_key.private_numbers().private_value
    priv_hex = format(priv_int, '064x')
    pub_bytes = _public_key_bytes(priv_key.public_key())
    pub_hex = pub_bytes.hex()
    address = derive_address(pub_hex)
    return {
        "private_key": priv_hex,
        "public_key":  pub_hex,
        "address":     address,
    }


def derive_address(public_key_hex: str) -> str:
    """
    Derive a 20-byte address from a public key.
    address = "0x" + SHA256(pubkey_bytes)[-20:].hex()
    """
    pub_bytes = bytes.fromhex(public_key_hex)
    digest = hashlib.sha256(pub_bytes).digest()
    return "0x" + digest[-20:].hex()


def private_key_to_public_key(private_hex: str) -> str:
    """Return the public key hex for a given private key hex."""
    priv = _load_private_key(private_hex)
    return _public_key_bytes(priv.public_key()).hex()


def get_private_key_object(private_hex: str) -> EllipticCurvePrivateKey:
    """Return a cryptography EllipticCurvePrivateKey from hex."""
    return _load_private_key(private_hex)


def get_public_key_object(public_hex: str) -> EllipticCurvePublicKey:
    """Return a cryptography EllipticCurvePublicKey from hex."""
    from cryptography.hazmat.primitives.asymmetric.ec import (
        EllipticCurvePublicKey,
        SECP256K1,
    )
    from cryptography.hazmat.primitives.serialization import load_der_public_key
    pub_bytes = bytes.fromhex(public_hex)
    # Load from uncompressed point
    from cryptography.hazmat.primitives.asymmetric.ec import (
        EllipticCurvePublicNumbers,
        SECP256K1,
    )
    # pub_bytes is 65 bytes: 04 || x(32) || y(32)
    if pub_bytes[0] != 0x04 or len(pub_bytes) != 65:
        raise ValueError("Expected uncompressed 65-byte public key (04 || x || y)")
    x = int.from_bytes(pub_bytes[1:33], 'big')
    y = int.from_bytes(pub_bytes[33:65], 'big')
    pub_numbers = EllipticCurvePublicNumbers(x=x, y=y, curve=SECP256K1())
    return pub_numbers.public_key(default_backend())