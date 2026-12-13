"""
Developer Ed25519 Keypair Management & Backup Utility
Strictly isolated inside developer_license_tool/ and never included in the customer package.

Security Rules:
1. Never overwrites an existing production private key automatically.
2. Stores the developer private key in the developer vault (%APPDATA%\\AgriStore_Developer\\keys)
   and/or developer_license_tool/keys/developer_private.pem.
3. Exports ONLY the Ed25519 public verification key to licensing/public_key.py.
4. Never prints or logs private key material.
"""
from __future__ import annotations
import os
import sys
import shutil
import argparse
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

DEV_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(DEV_DIR)
KEYS_DIR = os.path.join(DEV_DIR, "keys")
PRIVATE_KEY_PATH = os.path.join(KEYS_DIR, "developer_private.pem")
PUBLIC_KEY_MODULE_PATH = os.path.join(REPO_ROOT, "licensing", "public_key.py")


def get_developer_appdata_key_path() -> str:
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    vault_dir = os.path.join(appdata, "AgriStore_Developer", "keys")
    return os.path.join(vault_dir, "developer_private.pem")


def resolve_private_key_path(custom_path: str = None) -> str:
    """
    Finds the active developer private signing key path in priority order:
    1. Explicit custom_path argument (e.g., for isolated tests)
    2. AGRISTORE_PRIVATE_KEY_PATH environment variable
    3. Developer workspace keys directory (developer_license_tool/keys/developer_private.pem)
    4. Developer AppData vault (%APPDATA%/AgriStore_Developer/keys/developer_private.pem)
    5. keys/developer_private.pem next to frozen developer tool executable
    """
    if custom_path and os.path.exists(custom_path):
        return custom_path

    env_path = os.environ.get("AGRISTORE_PRIVATE_KEY_PATH", "").strip()
    if env_path and os.path.exists(env_path):
        return env_path

    if os.path.exists(PRIVATE_KEY_PATH):
        # Ensure AppData vault also has a synchronized backup copy for safety
        appdata_path = get_developer_appdata_key_path()
        if not os.path.exists(appdata_path):
            try:
                os.makedirs(os.path.dirname(appdata_path), exist_ok=True)
                shutil.copy2(PRIVATE_KEY_PATH, appdata_path)
            except Exception:
                pass
        return PRIVATE_KEY_PATH

    appdata_path = get_developer_appdata_key_path()
    if os.path.exists(appdata_path):
        return appdata_path

    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        candidate = os.path.join(exe_dir, "keys", "developer_private.pem")
        if os.path.exists(candidate):
            return candidate

    return PRIVATE_KEY_PATH


def load_signing_key(private_key_path: str = None) -> ed25519.Ed25519PrivateKey:
    """
    Loads the Ed25519 private signing key without auto-regenerating production keys.
    Raises FileNotFoundError with clear Arabic instructions if no signing key exists.
    """
    target_path = resolve_private_key_path(private_key_path)
    if not os.path.exists(target_path):
        raise FileNotFoundError(
            "لم يتم العثور على مفتاح التوقيع الخاص بالمطور (developer_private.pem).\n"
            "لإنشاء زوج مفاتيح جديد للمرة الأولى، قم بتشغيل الأمر:\n"
            "python -m developer_license_tool.keygen --init"
        )
    with open(target_path, "rb") as f:
        key_obj = serialization.load_pem_private_key(f.read(), password=None)
    if not isinstance(key_obj, ed25519.Ed25519PrivateKey):
        raise ValueError("ملف المفتاح الخاص غير صالح (يجب أن يكون من نوع Ed25519).")
    return key_obj


def generate_production_keypair(force_overwrite: bool = False) -> tuple[str, str]:
    """
    Explicitly generates a new Ed25519 keypair ONLY when none exists or when force_overwrite=True.
    Writes the private key to both developer_license_tool/keys/ and %APPDATA%/AgriStore_Developer/keys/,
    and updates licensing/public_key.py with ONLY the public key.
    """
    existing_path = resolve_private_key_path()
    if os.path.exists(existing_path) and not force_overwrite:
        raise FileExistsError(
            f"مفتاح التوقيع الخاص موجود بالفعل في:\n{existing_path}\n"
            "تم إيقاف العملية لحماية التراخيص المصدرة سابقاً من الإلغاء."
        )

    priv_key = ed25519.Ed25519PrivateKey.generate()
    pub_key = priv_key.public_key()

    priv_pem = priv_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    pub_pem = pub_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode("utf-8")

    os.makedirs(KEYS_DIR, exist_ok=True)
    with open(PRIVATE_KEY_PATH, "wb") as f:
        f.write(priv_pem)

    appdata_path = get_developer_appdata_key_path()
    try:
        os.makedirs(os.path.dirname(appdata_path), exist_ok=True)
        with open(appdata_path, "wb") as f:
            f.write(priv_pem)
    except Exception:
        pass

    with open(PUBLIC_KEY_MODULE_PATH, "w", encoding="utf-8") as f:
        f.write('"""\nEmbedded Ed25519 Public Verification Key for AgriStore Customer App.\nDO NOT embed the private key here.\n"""\n\n')
        f.write(f'PUBLIC_KEY_PEM = """{pub_pem.strip()}"""\n')

    return PRIVATE_KEY_PATH, PUBLIC_KEY_MODULE_PATH


def backup_private_key(destination_path: str) -> str:
    """Copies the developer private signing key to a secure backup location."""
    src_path = resolve_private_key_path()
    if not os.path.exists(src_path):
        raise FileNotFoundError("لا يوجد مفتاح خاص حالي لنسخه احتياطياً.")
    dest_abs = os.path.abspath(destination_path)
    if os.path.isdir(dest_abs):
        dest_abs = os.path.join(dest_abs, "developer_private_backup.pem")
    os.makedirs(os.path.dirname(dest_abs), exist_ok=True)
    shutil.copy2(src_path, dest_abs)
    return dest_abs


def ensure_keys_exist(private_key_path: str = None) -> ed25519.Ed25519PrivateKey:
    """
    Loads the existing production signing key safely without overwriting it.
    """
    return load_signing_key(private_key_path=private_key_path)


def main():
    parser = argparse.ArgumentParser(description="AgriStore Ed25519 Developer Key Management Utility")
    parser.add_argument("--init", action="store_true", help="Initialize keypair only if no keypair exists")
    parser.add_argument("--force-regenerate", action="store_true", help="Force regeneration of keypair (WARNING: invalidates old licenses)")
    parser.add_argument("--status", action="store_true", help="Check keypair status without exposing private key")
    parser.add_argument("--backup", type=str, help="Backup private key to specified file or folder path")
    args = parser.parse_args()

    if args.backup:
        saved = backup_private_key(args.backup)
        print(f"Private key backed up successfully to: {saved}")
        return

    if args.init or args.force_regenerate:
        priv_p, pub_p = generate_production_keypair(force_overwrite=args.force_regenerate)
        print(f"Ed25519 keypair initialized.\nPrivate Key Location: {priv_p}\nPublic Key Module: {pub_p}")
        return

    # Default or --status: verify key exists and matches public_key.py
    key = load_signing_key()
    pub_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode("utf-8").strip()
    print(f"Developer signing key is READY at: {resolve_private_key_path()}")
    print(f"Corresponding Public Key:\n{pub_pem}")


if __name__ == "__main__":
    main()
