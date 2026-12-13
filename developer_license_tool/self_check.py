"""Headless check for the built licence tool.

Run with:

    AgriStoreLicenseTool.exe --self-check

It uses a throw-away %APPDATA% so it can never touch the developer's real key,
creates a keypair the way the first-run panel does, signs a licence for a made
up device, and verifies it both with the public key of that new pair and with
the public key compiled into the customer app. The last check is expected to
fail on purpose: it proves the warning in the panel is true - a licence signed
with a new key does not work in a build that carries the old public key.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import traceback

FAKE_DEVICE = "AGRI-1111-2222-3333-4444"


def run_self_check() -> int:
    result = {"ok": False, "checks": [], "python": sys.version.split()[0]}
    temp_root = tempfile.mkdtemp(prefix="agristore-keycheck-")
    previous_appdata = os.environ.get("APPDATA")
    previous_env_key = os.environ.pop("AGRISTORE_PRIVATE_KEY_PATH", None)
    os.environ["APPDATA"] = temp_root

    def check(name: str, passed: bool, detail: str = "") -> None:
        result["checks"].append({"check": name, "passed": bool(passed), "detail": str(detail)})

    try:
        from developer_license_tool import key_store
        from developer_license_tool.license_generator import create_signed_license
        from licensing.license_verifier import LicenseVerifier

        check("no signing key on a clean machine", not key_store.has_signing_key(),
              "candidates: " + " | ".join(p for p in key_store.candidate_paths() if p))

        key_path, public_pem = key_store.generate_keypair()
        result["key_path"] = key_path
        check("keypair created under %APPDATA%", os.path.exists(key_path) and key_path.startswith(temp_root), key_path)
        check("the new key is the one that resolves", key_store.resolve_private_key_path() == key_path)
        check("generated key does not match the app build key", not key_store.matches_app_build(public_pem))

        license_path = os.path.join(temp_root, "license.lic")
        ok, message, document = create_signed_license(
            device_fingerprint=FAKE_DEVICE,
            output_path=license_path,
            private_key_path=key_path,
        )
        check("licence signed and written", bool(ok) and os.path.exists(license_path), message.replace("\n", " "))

        new_verifier = LicenseVerifier(public_key_pem=public_pem)
        good_ok, good_msg, _payload = new_verifier.verify_license_file(license_path, expected_hwid=FAKE_DEVICE)
        check("licence verifies against the new public key", good_ok, good_msg)

        other_ok, other_msg, _ = new_verifier.verify_license_data(document, expected_hwid="AGRI-9999-8888-7777-6666")
        check("licence is refused on another device", not other_ok, other_msg[:80])

        app_ok, app_msg, _ = LicenseVerifier().verify_license_data(document, expected_hwid=FAKE_DEVICE)
        check("licence is refused by the app build's own public key (expected)", not app_ok, app_msg[:80])

        result["ok"] = all(item["passed"] for item in result["checks"])
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], file=sys.stderr)
    finally:
        if previous_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = previous_appdata
        if previous_env_key is not None:
            os.environ["AGRISTORE_PRIVATE_KEY_PATH"] = previous_env_key
        shutil.rmtree(temp_root, ignore_errors=True)

    out_path = os.environ.get("AGRISTORE_SELF_CHECK_OUT", "").strip()
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1
