"""
Private Developer License Generator (Ed25519 Signer)
Strictly isolated in developer_license_tool/ and never bundled with the customer application.

Signs a canonical JSON payload containing:
- schema_version (1)
- product_id ("AgriStore")
- license_id (unique ID per issued license)
- device_fingerprint (exact AGRI-XXXX-XXXX-XXXX-XXXX hardware ID)
- license_type ("lifetime_single_pc")
- lifetime_validity (True)
- issued_at (ISO-8601 local issuance timestamp; informational, never expires)
- shop_name (optional; not required for activation)
"""
from __future__ import annotations
import os
import json
import uuid
import base64
from datetime import datetime
from developer_license_tool.keygen import load_signing_key
from licensing.fingerprint import normalize_device_id, validate_device_id_format

SUPPORTED_LICENSE_TYPES = {"lifetime_single_pc", "SINGLE_PC_LIFETIME"}
DEFAULT_PRODUCT_ID = "AgriStore"


def canonical_payload_bytes(payload: dict) -> bytes:
    """Deterministic canonical JSON serialization (UTF-8, sorted keys, compact separators)."""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def generate_license_id() -> str:
    """Generates a unique License ID such as LIC-2026-8F4A9C12."""
    short_hex = uuid.uuid4().hex[:8].upper()
    return f"LIC-{datetime.now().year}-{short_hex}"


def create_signed_license(
    shop_name: str = "",
    device_fingerprint: str = "",
    license_id: str = None,
    output_path: str = None,
    license_type: str = "lifetime_single_pc",
    product_id: str = DEFAULT_PRODUCT_ID,
    private_key=None,
    private_key_path: str = None,
) -> tuple[bool, str, dict]:
    """
    Creates and signs an offline lifetime single-PC license for AgriStore.
    Note: shop_name is completely optional. If the caller passes the Device ID as the first
    positional argument (create_signed_license("AGRI-...")), it is automatically recognized.
    """
    arg1 = (shop_name or "").strip()
    arg2 = (device_fingerprint or "").strip()

    # Support calling create_signed_license("AGRI-XXXX-XXXX-XXXX-XXXX") with Device ID as first arg
    if not arg2 and validate_device_id_format(arg1):
        raw_hwid = arg1
        clean_shop_name = ""
    else:
        raw_hwid = arg2
        clean_shop_name = arg1

    norm_hwid = normalize_device_id(raw_hwid)
    if not norm_hwid:
        return False, "يرجى إدخال معرف الجهاز (Device ID) الخاص بالعميل.", {}

    if not validate_device_id_format(norm_hwid):
        return (
            False,
            "صيغة معرف الجهاز (Device ID) غير صالحة.\n"
            "يجب أن تكون بالصيغة القياسية: AGRI-XXXX-XXXX-XXXX-XXXX (أحرف ست عشرية 0-9 و A-F).",
            {}
        )

    lic_type = (license_type or "lifetime_single_pc").strip()
    if lic_type not in SUPPORTED_LICENSE_TYPES:
        return False, f"نوع الترخيص غير مدعوم: {lic_type}", {}

    prod_id = (product_id or DEFAULT_PRODUCT_ID).strip()
    if prod_id != DEFAULT_PRODUCT_ID:
        return False, f"معرف البرنامج غير صالح: {prod_id}", {}

    lic_id = (license_id or "").strip() or generate_license_id()

    try:
        signer = private_key if private_key is not None else load_signing_key(private_key_path=private_key_path)
    except Exception as e:
        return False, f"تعذر تحميل مفتاح التوقيع الرقمي للمطور:\n{str(e)}", {}

    payload = {
        "schema_version": 1,
        "product_id": prod_id,
        "license_id": lic_id,
        "device_fingerprint": norm_hwid,
        "license_type": lic_type,
        "lifetime_validity": True,
        "issued_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
    }
    if clean_shop_name:
        payload["shop_name"] = clean_shop_name

    try:
        msg_bytes = canonical_payload_bytes(payload)
        signature_bytes = signer.sign(msg_bytes)
        signature_b64 = base64.b64encode(signature_bytes).decode("ascii")
    except Exception:
        return False, "حدث خطأ أثناء إنشاء التوقيع الرقمي Ed25519.", {}

    license_doc = {
        "payload": payload,
        "signature": signature_b64,
    }

    if output_path:
        try:
            abs_out = os.path.abspath(output_path)
            os.makedirs(os.path.dirname(abs_out), exist_ok=True)
            with open(abs_out, "w", encoding="utf-8") as f:
                json.dump(license_doc, f, ensure_ascii=False, indent=2)
        except Exception as e:
            return False, f"تعذر حفظ ملف الترخيص في المسار المحدد:\n{str(e)}", {}

    return (
        True,
        f"تم إصدار وتوقيع ملف الترخيص الرقمي الدائم بنجاح!\n"
        f"معرف الترخيص: {lic_id}\n"
        f"معرف الجهاز: {norm_hwid}",
        license_doc,
    )
