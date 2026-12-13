"""
Offline Ed25519 License Verifier for AgriStore Customer Application
Uses ONLY the embedded public verification key to validate:
1. Cryptographic Ed25519 signature integrity and authenticity
2. Strict license schema version, field types, product_id ("AgriStore"), and lifetime validity
3. Exact hardware fingerprint binding with the local Windows PC
4. Per-user persistent license storage (%LOCALAPPDATA%\\AgriStore\\licensing\\license.lic)
   completely independent of the SQLite business database.
"""
from __future__ import annotations
import os
import sys
import json
import base64
from datetime import datetime
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature
from licensing.public_key import PUBLIC_KEY_PEM
from licensing.fingerprint import (
    get_device_fingerprint,
    normalize_device_id,
    validate_device_id_format,
)

ALLOWED_TOP_LEVEL_KEYS = {"payload", "signature"}
REQUIRED_PAYLOAD_FIELDS = {
    "schema_version",
    "product_id",
    "license_id",
    "device_fingerprint",
    "license_type",
    "lifetime_validity",
    "issued_at",
}
ALLOWED_PAYLOAD_FIELDS = REQUIRED_PAYLOAD_FIELDS | {"shop_name", "notes"}
SUPPORTED_LICENSE_TYPES = {"lifetime_single_pc", "SINGLE_PC_LIFETIME"}
EXPECTED_PRODUCT_ID = "AgriStore"


def get_user_license_dir() -> str:
    """Returns the per-user AppData directory for storing the activated license file."""
    local_appdata = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
    lic_dir = os.path.join(local_appdata, "AgriStore", "licensing")
    os.makedirs(lic_dir, exist_ok=True)
    return lic_dir


def get_default_license_path() -> str:
    """Returns the canonical per-user license file path outside the installation directory."""
    return os.path.join(get_user_license_dir(), "license.lic")


LEGACY_WORKSPACE_LICENSE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "license.lic")
DEFAULT_LICENSE_FILE = get_default_license_path()


def canonical_payload_bytes(payload: dict) -> bytes:
    """Produces deterministic canonical JSON bytes for signing/verification."""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


class LicenseVerifier:
    def __init__(self, license_file_path: str = None, public_key_pem: str = None):
        self.license_file_path = license_file_path or DEFAULT_LICENSE_FILE
        pem_str = public_key_pem or PUBLIC_KEY_PEM
        self.public_key = serialization.load_pem_public_key(pem_str.encode("utf-8"))

    def verify_license_data(self, license_doc: dict, expected_hwid: str = None) -> tuple[bool, str, dict]:
        """
        Verifies a parsed license dictionary containing 'payload' and 'signature'.
        Enforces strict schema validation, Ed25519 signature verification, and Device ID binding.
        Returns (is_valid, arabic_message, payload_dict).
        """
        if not isinstance(license_doc, dict):
            return False, "هيكل ملف الترخيص غير صالح.", {}

        # Reject unknown top-level keys
        unknown_top = set(license_doc.keys()) - ALLOWED_TOP_LEVEL_KEYS
        if unknown_top:
            return False, "ملف الترخيص يحتوي على حقول خارجية غير معتمدة.", {}

        payload = license_doc.get("payload")
        sig_b64 = license_doc.get("signature")

        if not isinstance(payload, dict) or not isinstance(sig_b64, str) or not sig_b64.strip():
            return False, "ملف الترخيص ناقص أو لا يحتوي على التوقيع الرقمي.", {}

        # 1. Verify cryptographic Ed25519 signature over canonical payload bytes FIRST
        try:
            sig_bytes = base64.b64decode(sig_b64.strip(), validate=True)
            if len(sig_bytes) != 64:
                return False, "طول التوقيع الرقمي غير صالح.", {}
            msg_bytes = canonical_payload_bytes(payload)
            self.public_key.verify(sig_bytes, msg_bytes)
        except (InvalidSignature, ValueError, Exception):
            return False, "التوقيع الرقمي لملف الترخيص غير صحيح أو تم التلاعب بمحتويات الملف!", {}

        # 2. Strict schema check: reject unknown fields or missing required fields
        unknown_fields = set(payload.keys()) - ALLOWED_PAYLOAD_FIELDS
        if unknown_fields:
            return False, "ملف الترخيص يحتوي على حقول غير معروفة داخل البيانات الموقعة.", {}

        missing_fields = REQUIRED_PAYLOAD_FIELDS - set(payload.keys())
        if missing_fields:
            return False, "ملف الترخيص ناقص ولا يحتوي على جميع الحقول الإلزامية.", {}

        # 3. Validate schema_version (must be exact int 1, not bool)
        schema_ver = payload.get("schema_version")
        if type(schema_ver) is not int or schema_ver != 1:
            return False, "إصدار ملف الترخيص غير مدعوم.", {}

        # 4. Validate product_id
        prod_id = payload.get("product_id")
        if not isinstance(prod_id, str) or prod_id.strip() != EXPECTED_PRODUCT_ID:
            return False, "ملف الترخيص هذا غير مخصص لبرنامج AgriStore.", {}

        # 5. Validate license_id
        lic_id = payload.get("license_id")
        if not isinstance(lic_id, str) or not lic_id.strip():
            return False, "معرف الترخيص الفريد (License ID) مفقود أو غير صالح.", {}

        # 6. Validate license_type and lifetime_validity (must be exact bool True)
        lic_type = payload.get("license_type")
        lifetime_flag = payload.get("lifetime_validity")
        if (
            not isinstance(lic_type, str)
            or lic_type not in SUPPORTED_LICENSE_TYPES
            or type(lifetime_flag) is not bool
            or lifetime_flag is not True
        ):
            return False, "نوع الترخيص غير صالح لهذه النسخة (يتطلب ترخيصاً دائماً لجهاز واحد).", {}

        # 7. Validate issued_at timestamp (informational; lifetime license never expires)
        issued_at = payload.get("issued_at")
        if not isinstance(issued_at, str) or not issued_at.strip():
            return False, "تاريخ إصدار الترخيص مفقود أو غير صالح.", {}
        try:
            datetime.fromisoformat(issued_at.strip().replace("Z", "+00:00"))
        except ValueError:
            return False, "صيغة تاريخ إصدار الترخيص غير صالحة.", {}

        # 8. Validate optional shop_name / notes types if present
        if "shop_name" in payload and not isinstance(payload["shop_name"], str):
            return False, "حقل اسم المؤسسة في ملف الترخيص غير صالح.", {}
        if "notes" in payload and not isinstance(payload["notes"], str):
            return False, "حقل الملاحظات في ملف الترخيص غير صالح.", {}

        # 9. Verify Hardware Fingerprint Format & Local PC Binding
        raw_licensed_hwid = payload.get("device_fingerprint")
        if not isinstance(raw_licensed_hwid, str):
            return False, "معرف الجهاز داخل ملف الترخيص غير صالح.", {}

        licensed_hwid = normalize_device_id(raw_licensed_hwid)
        if not validate_device_id_format(licensed_hwid):
            return False, "صيغة معرف الجهاز داخل ملف الترخيص غير صالحة.", {}

        try:
            local_hwid = normalize_device_id(expected_hwid or get_device_fingerprint())
        except Exception as e:
            return False, f"تعذر قراءة معرف الجهاز الحالي للتحقق من الترخيص: {str(e)}", {}

        if licensed_hwid != local_hwid:
            return (
                False,
                f"ملف الترخيص هذا مخصص لجهاز كمبيوتر آخر ({licensed_hwid}) ولا يعمل على هذا الجهاز ({local_hwid}).",
                {}
            )

        return True, "تم التحقق من صحة الترخيص الرقمي الدائم بنجاح!", payload

    def verify_license_file(self, filepath: str = None, expected_hwid: str = None) -> tuple[bool, str, dict]:
        """
        Reads and verifies a license file from disk.
        If checking the default path and the per-user AppData file does not exist yet,
        checks if a valid workspace license.lic exists and migrates it to AppData.
        """
        target = filepath or self.license_file_path
        if not os.path.exists(target):
            if (
                filepath is None
                and os.path.abspath(target) == os.path.abspath(DEFAULT_LICENSE_FILE)
                and not getattr(sys, "frozen", False)
                and os.path.exists(LEGACY_WORKSPACE_LICENSE_FILE)
            ):
                ok_leg, msg_leg, payload_leg = self._verify_single_file(
                    LEGACY_WORKSPACE_LICENSE_FILE, expected_hwid=expected_hwid
                )
                if ok_leg:
                    try:
                        os.makedirs(os.path.dirname(os.path.abspath(DEFAULT_LICENSE_FILE)), exist_ok=True)
                        with open(LEGACY_WORKSPACE_LICENSE_FILE, "r", encoding="utf-8") as src_f:
                            content = src_f.read()
                        with open(DEFAULT_LICENSE_FILE, "w", encoding="utf-8") as dst_f:
                            dst_f.write(content)
                    except Exception:
                        pass
                    return ok_leg, msg_leg, payload_leg
            return False, "لم يتم العثور على ملف الترخيص على هذا الجهاز.", {}

        return self._verify_single_file(target, expected_hwid=expected_hwid)

    def _verify_single_file(self, target: str, expected_hwid: str = None) -> tuple[bool, str, dict]:
        try:
            if os.path.getsize(target) == 0:
                return False, "ملف الترخيص فارغ أو تالف.", {}
            if os.path.getsize(target) > 256 * 1024:
                return False, "حجم ملف الترخيص غير طبيعي أو غير صالح.", {}
            with open(target, "r", encoding="utf-8") as f:
                raw_text = f.read()
            doc = json.loads(raw_text)
            return self.verify_license_data(doc, expected_hwid=expected_hwid)
        except json.JSONDecodeError:
            return False, "ملف الترخيص تالف أو بصيغة غير صالحة (JSON غير سليم).", {}
        except Exception as e:
            return False, f"ملف الترخيص تالف أو غير قابل للقراءة: {str(e)}", {}

    def install_and_activate(self, source_file_path: str, expected_hwid: str = None) -> tuple[bool, str, dict]:
        """
        Validates an imported license file and persists it in the per-user AppData
        licensing directory (%LOCALAPPDATA%\\AgriStore\\licensing\\license.lic).
        Completely independent from the SQLite business database.
        """
        if not source_file_path or not os.path.exists(source_file_path):
            return False, "لم يتم العثور على ملف الترخيص المختار.", {}

        ok, msg, payload = self._verify_single_file(source_file_path, expected_hwid=expected_hwid)
        if not ok:
            return False, msg, {}

        try:
            with open(source_file_path, "r", encoding="utf-8") as f:
                raw_content = f.read()

            dest_path = os.path.abspath(self.license_file_path)
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            if os.path.abspath(source_file_path) != dest_path:
                with open(dest_path, "w", encoding="utf-8") as out_f:
                    out_f.write(raw_content)

            return True, "تم تفعيل النسخة التجارية مدى الحياة على هذا الجهاز بنجاح!", payload
        except Exception as e:
            return False, f"حدث خطأ أثناء حفظ ملف التفعيل على الجهاز: {str(e)}", {}
