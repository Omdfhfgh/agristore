"""Signing-key handling for the AgriStore licence tool (developer side only).

Resolution order for the Ed25519 private key, first hit wins:

1. keys\\developer_private.pem beside the tool (or the repository root when
   running from source)
2. %APPDATA%\\AgriStore_Developer\\keys\\developer_private.pem
3. the path in AGRISTORE_PRIVATE_KEY_PATH

Nothing here ever writes a key into the repository, and no key is embedded in
the built executable: the tool generates a keypair on the developer's machine
when it cannot find one.
"""
from __future__ import annotations

import os
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

KEY_FILENAME = "developer_private.pem"


def tool_dir() -> str:
    """Folder holding the executable (frozen) or the repository root (source)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def beside_tool_path() -> str:
    return os.path.join(tool_dir(), "keys", KEY_FILENAME)


def appdata_key_path() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "AgriStore_Developer", "keys", KEY_FILENAME)


def env_key_path() -> str:
    return (os.environ.get("AGRISTORE_PRIVATE_KEY_PATH") or "").strip()


def candidate_paths() -> list:
    return [beside_tool_path(), appdata_key_path(), env_key_path()]


def resolve_private_key_path() -> str:
    for path in candidate_paths():
        if path and os.path.exists(path):
            return path
    return ""


def has_signing_key() -> bool:
    return bool(resolve_private_key_path())


def load_private_key(path: str = "") -> ed25519.Ed25519PrivateKey:
    target = path or resolve_private_key_path()
    if not target or not os.path.exists(target):
        raise FileNotFoundError("no signing key")
    with open(target, "rb") as handle:
        return serialization.load_pem_private_key(handle.read(), password=None)


def public_pem_of(private_key: ed25519.Ed25519PrivateKey) -> str:
    return private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")


def public_pem_from_file(path: str = "") -> str:
    return public_pem_of(load_private_key(path))


def generate_keypair(overwrite: bool = False) -> tuple:
    """Creates a new Ed25519 keypair, writes the private key under %APPDATA%.

    Returns (private_key_path, public_key_pem). Refuses to replace an existing
    key unless overwrite is True, because a replacement invalidates every
    licence issued with the previous key.
    """
    target = appdata_key_path()
    if os.path.exists(target) and not overwrite:
        raise FileExistsError(target)

    private_key = ed25519.Ed25519PrivateKey.generate()
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )

    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(pem)
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass

    return target, public_pem_of(private_key)


def app_build_public_pem() -> str:
    """The public key compiled into the current app build, or '' if unknown."""
    try:
        from licensing.public_key import PUBLIC_KEY_PEM

        return (PUBLIC_KEY_PEM or "").strip()
    except Exception:
        return ""


def matches_app_build(public_pem: str) -> bool:
    reference = app_build_public_pem()
    if not reference or not public_pem:
        return False
    return reference.strip() == public_pem.strip()
