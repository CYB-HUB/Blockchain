"""
ECDSA signing and verification.

Sign  : ECDSA over SECP256K1 using SHA-256 as the digest algorithm.
Verify: public key + signature + message → bool

Signatures are DER-encoded and stored as hex strings.
"""
from cryptography.hazmat.primitives.asymmetric.ec import ECDSA
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.exceptions import InvalidSignature

from .keys import get_private_key_object, get_public_key_object


def sign(private_key_hex: str, message: bytes) -> str:
    """
    Sign a message with the given private key.
    
    Args:
        private_key_hex: 64-char hex private key
        message: raw bytes to sign
    
    Returns:
        DER-encoded signature as a hex string
    """
    priv = get_private_key_object(private_key_hex)
    signature_bytes = priv.sign(message, ECDSA(SHA256()))
    return signature_bytes.hex()


def verify(public_key_hex: str, message: bytes, signature_hex: str) -> bool:
    """
    Verify an ECDSA signature.
    
    Args:
        public_key_hex: 130-char hex public key (uncompressed)
        message:        raw bytes that were signed
        signature_hex:  DER-encoded signature as hex
    
    Returns:
        True if valid, False otherwise
    """
    try:
        pub = get_public_key_object(public_key_hex)
        sig_bytes = bytes.fromhex(signature_hex)
        pub.verify(sig_bytes, message, ECDSA(SHA256()))
        return True
    except (InvalidSignature, ValueError, Exception):
        return False


def sign_dict(private_key_hex: str, data: dict) -> str:
    """
    Sign the canonical JSON representation of a dictionary.
    Keys are sorted for determinism.
    """
    import json
    serialized = json.dumps(data, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return sign(private_key_hex, serialized)


def verify_dict(public_key_hex: str, data: dict, signature_hex: str) -> bool:
    """
    Verify a signature over the canonical JSON of a dictionary.
    """
    import json
    serialized = json.dumps(data, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return verify(public_key_hex, serialized, signature_hex)