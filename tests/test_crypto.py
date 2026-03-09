"""tests/test_crypto.py — Unit tests for crypto module."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import unittest
from src.crypto.hashing import sha256, double_sha256, hash_dict, merkle_root
from src.crypto.keys import generate_keypair, derive_address, private_key_to_public_key
from src.crypto.signatures import sign, verify, sign_dict, verify_dict


class TestHashing(unittest.TestCase):

    def test_sha256_known_value(self):
        h = sha256(b'hello')
        self.assertEqual(h, '2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824')

    def test_sha256_empty(self):
        h = sha256(b'')
        self.assertEqual(len(h), 64)

    def test_double_sha256(self):
        h = double_sha256(b'test')
        self.assertIsInstance(h, str)
        self.assertEqual(len(h), 64)
        self.assertNotEqual(h, sha256(b'test'))

    def test_hash_dict_deterministic(self):
        d = {"b": 2, "a": 1, "c": [3, 4]}
        h1 = hash_dict(d)
        h2 = hash_dict({"c": [3, 4], "a": 1, "b": 2})  # different key order
        self.assertEqual(h1, h2)

    def test_hash_dict_different(self):
        h1 = hash_dict({"a": 1})
        h2 = hash_dict({"a": 2})
        self.assertNotEqual(h1, h2)

    def test_merkle_root_empty(self):
        mr = merkle_root([])
        self.assertEqual(len(mr), 64)

    def test_merkle_root_single(self):
        h = sha256(b'only')
        mr = merkle_root([h])
        self.assertEqual(mr, h)

    def test_merkle_root_two(self):
        h1 = sha256(b'a')
        h2 = sha256(b'b')
        mr = merkle_root([h1, h2])
        self.assertEqual(len(mr), 64)
        self.assertNotEqual(mr, h1)
        self.assertNotEqual(mr, h2)

    def test_merkle_root_odd(self):
        hashes = [sha256(str(i).encode()) for i in range(3)]
        mr = merkle_root(hashes)
        self.assertEqual(len(mr), 64)

    def test_merkle_root_deterministic(self):
        hashes = [sha256(str(i).encode()) for i in range(5)]
        self.assertEqual(merkle_root(hashes), merkle_root(hashes))

    def test_merkle_root_order_sensitive(self):
        hashes = [sha256(str(i).encode()) for i in range(4)]
        reversed_hashes = list(reversed(hashes))
        self.assertNotEqual(merkle_root(hashes), merkle_root(reversed_hashes))


class TestKeys(unittest.TestCase):

    def setUp(self):
        self.kp = generate_keypair()

    def test_keypair_structure(self):
        self.assertIn("private_key", self.kp)
        self.assertIn("public_key",  self.kp)
        self.assertIn("address",     self.kp)

    def test_private_key_length(self):
        self.assertEqual(len(self.kp["private_key"]), 64)

    def test_public_key_length(self):
        self.assertEqual(len(self.kp["public_key"]), 130)

    def test_address_format(self):
        addr = self.kp["address"]
        self.assertTrue(addr.startswith("0x"))
        self.assertEqual(len(addr), 42)

    def test_address_derivation_consistent(self):
        addr1 = derive_address(self.kp["public_key"])
        addr2 = self.kp["address"]
        self.assertEqual(addr1, addr2)

    def test_different_keypairs(self):
        kp2 = generate_keypair()
        self.assertNotEqual(self.kp["private_key"], kp2["private_key"])
        self.assertNotEqual(self.kp["address"],     kp2["address"])

    def test_private_to_public(self):
        pub = private_key_to_public_key(self.kp["private_key"])
        self.assertEqual(pub, self.kp["public_key"])


class TestSignatures(unittest.TestCase):

    def setUp(self):
        self.kp = generate_keypair()

    def test_sign_and_verify(self):
        msg = b"hello blockchain"
        sig = sign(self.kp["private_key"], msg)
        self.assertTrue(verify(self.kp["public_key"], msg, sig))

    def test_tampered_message_rejected(self):
        msg = b"original"
        sig = sign(self.kp["private_key"], msg)
        self.assertFalse(verify(self.kp["public_key"], b"tampered", sig))

    def test_wrong_key_rejected(self):
        kp2 = generate_keypair()
        msg = b"test"
        sig = sign(self.kp["private_key"], msg)
        self.assertFalse(verify(kp2["public_key"], msg, sig))

    def test_invalid_signature_rejected(self):
        self.assertFalse(verify(self.kp["public_key"], b"test", "deadbeef"))

    def test_sign_dict(self):
        data = {"amount": 10, "to": "0xabc", "nonce": 1}
        sig = sign_dict(self.kp["private_key"], data)
        self.assertTrue(verify_dict(self.kp["public_key"], data, sig))

    def test_sign_dict_key_order_invariant(self):
        data1 = {"amount": 10, "to": "0xabc", "nonce": 1}
        data2 = {"nonce": 1, "to": "0xabc", "amount": 10}
        sig = sign_dict(self.kp["private_key"], data1)
        # Same content, different key order → same signature acceptance
        self.assertTrue(verify_dict(self.kp["public_key"], data2, sig))

    def test_sign_dict_tampered(self):
        data = {"amount": 10, "to": "0xabc", "nonce": 1}
        sig = sign_dict(self.kp["private_key"], data)
        tampered = {"amount": 99, "to": "0xabc", "nonce": 1}
        self.assertFalse(verify_dict(self.kp["public_key"], tampered, sig))


if __name__ == "__main__":
    unittest.main(verbosity=2)