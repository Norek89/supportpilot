"""Envelope encryption for tenant files (ADR 0008).

- A master key (from the environment) wraps one random data key per company.
- Files are encrypted with the company's data key using AES-256-GCM.
- The storage location is bound as associated data, so a ciphertext copied to another
  company's/document's location fails to decrypt.
"""

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_VERSION = b"\x01"
_NONCE_BYTES = 12
_WRAP_AAD = b"supportpilot:company-data-key:v1"


class DecryptionError(Exception):
    pass


class EnvelopeCipher:
    def __init__(self, master_key: bytes) -> None:
        if len(master_key) != 32:
            raise ValueError("master key must be 32 bytes")
        self._master = AESGCM(master_key)

    def new_wrapped_data_key(self) -> bytes:
        return self._seal(self._master, AESGCM.generate_key(bit_length=256), _WRAP_AAD)

    def unwrap_data_key(self, wrapped: bytes) -> bytes:
        return self._open(self._master, wrapped, _WRAP_AAD)

    def encrypt(self, data_key: bytes, plaintext: bytes, associated_data: bytes) -> bytes:
        return self._seal(AESGCM(data_key), plaintext, associated_data)

    def decrypt(self, data_key: bytes, blob: bytes, associated_data: bytes) -> bytes:
        return self._open(AESGCM(data_key), blob, associated_data)

    @staticmethod
    def _seal(aead: AESGCM, plaintext: bytes, associated_data: bytes) -> bytes:
        nonce = os.urandom(_NONCE_BYTES)
        return _VERSION + nonce + aead.encrypt(nonce, plaintext, associated_data)

    @staticmethod
    def _open(aead: AESGCM, blob: bytes, associated_data: bytes) -> bytes:
        if len(blob) < 1 + _NONCE_BYTES + 16 or blob[:1] != _VERSION:
            raise DecryptionError("unknown or truncated ciphertext")
        nonce, ciphertext = blob[1 : 1 + _NONCE_BYTES], blob[1 + _NONCE_BYTES :]
        try:
            return aead.decrypt(nonce, ciphertext, associated_data)
        except InvalidTag as exc:
            raise DecryptionError("authentication failed") from exc
