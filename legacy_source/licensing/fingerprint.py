"""
Windows Hardware Fingerprinting for AgriStore Offline Licensing
Collects stable, locally available Windows machine identifiers without requiring
administrator privileges:
1. Windows Cryptography MachineGuid (HKLM\\SOFTWARE\\Microsoft\\Cryptography\\MachineGuid)
2. Windows SystemInformation hardware identity (ComputerHardwareId, SystemManufacturer, SystemProductName)
3. CPU architecture and processor identifier

Normalizes all source identifiers and derives a deterministic SHA-256 Device ID
formatted as:
    AGRI-XXXX-XXXX-XXXX-XXXX

Used centrally by both the Customer Activation Screen, License Verifier,
and Developer License Generator.
"""
from __future__ import annotations
import os
import re
import hashlib
import platform
import winreg

DEVICE_ID_REGEX = re.compile(r"^AGRI-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}$")

_INVALID_PLACEHOLDERS = {
    "",
    "NONE",
    "NULL",
    "DEFAULT STRING",
    "TO BE FILLED BY O.E.M.",
    "TO BE FILLED BY OEM",
    "SYSTEM PRODUCT NAME",
    "SYSTEM MANUFACTURER",
    "UNKNOWN",
    "FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF",
    "00000000-0000-0000-0000-000000000000",
}


class FingerprintError(RuntimeError):
    """Raised when a reliable Windows machine fingerprint cannot be generated."""
    pass


def _normalize_token(value: str) -> str:
    if not value:
        return ""
    cleaned = re.sub(r"\s+", " ", str(value).strip().upper())
    cleaned = cleaned.strip("{}")
    if cleaned in _INVALID_PLACEHOLDERS:
        return ""
    return cleaned


def _get_registry_machine_guid() -> str:
    for flags in (winreg.KEY_READ | winreg.KEY_WOW64_64KEY, winreg.KEY_READ):
        try:
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
                0,
                flags
            )
            try:
                val, _ = winreg.QueryValueEx(key, "MachineGuid")
                norm = _normalize_token(val)
                if norm:
                    return norm
            finally:
                winreg.CloseKey(key)
        except Exception:
            continue
    return ""


def _get_system_hardware_info() -> str:
    for flags in (winreg.KEY_READ | winreg.KEY_WOW64_64KEY, winreg.KEY_READ):
        try:
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Control\SystemInformation",
                0,
                flags
            )
            try:
                parts = []
                # Note: BIOSVersion is intentionally excluded so routine BIOS updates do not break activation
                for field in ("ComputerHardwareId", "SystemManufacturer", "SystemProductName"):
                    try:
                        val, _ = winreg.QueryValueEx(key, field)
                        norm = _normalize_token(val)
                        if norm:
                            parts.append(f"{field.upper()}={norm}")
                    except Exception:
                        pass
                if parts:
                    return "|".join(parts)
            finally:
                winreg.CloseKey(key)
        except Exception:
            continue
    return ""


def _get_cpu_signature() -> str:
    mach = _normalize_token(platform.machine() or "")
    proc = _normalize_token(platform.processor() or os.environ.get("PROCESSOR_IDENTIFIER", ""))
    parts = [p for p in (mach, proc) if p]
    return ":".join(parts)


def normalize_device_id(device_id: str) -> str:
    """Normalizes user-entered Device ID string (trims whitespace, uppercases, normalizes dashes)."""
    if not isinstance(device_id, str):
        return ""
    cleaned = re.sub(r"\s+", "", device_id.strip().upper())
    # Replace common dash variants with standard ASCII hyphen
    cleaned = cleaned.replace("–", "-").replace("—", "-").replace("−", "-")
    return cleaned


def validate_device_id_format(device_id: str) -> bool:
    """Returns True if device_id matches the exact AGRI-XXXX-XXXX-XXXX-XXXX hexadecimal format."""
    norm = normalize_device_id(device_id)
    return bool(DEVICE_ID_REGEX.match(norm))


_cached_fingerprint = None


def get_device_fingerprint(force_refresh: bool = False) -> str:
    """
    Returns a deterministic, normalized 24-character hardware ID formatted as:
    AGRI-XXXX-XXXX-XXXX-XXXX
    Raises FingerprintError if reliable Windows machine identifiers are inaccessible.
    """
    global _cached_fingerprint
    if _cached_fingerprint is not None and not force_refresh:
        return _cached_fingerprint

    guid = _get_registry_machine_guid()
    sys_hw = _get_system_hardware_info()
    cpu = _get_cpu_signature()

    if not guid and not sys_hw:
        raise FingerprintError(
            "تعذر قراءة البصمة التعريفية لهذا الجهاز من نظام ويندوز. "
            "يرجى التأكد من سلامة إعدادات النظام (Registry MachineGuid / SystemInformation)."
        )

    raw_material = f"AGRISTORE_V1|GUID={guid or 'NA'}|HW={sys_hw or 'NA'}|CPU={cpu or 'NA'}"
    digest = hashlib.sha256(raw_material.encode("utf-8")).hexdigest().upper()
    p1, p2, p3, p4 = digest[0:4], digest[4:8], digest[8:12], digest[12:16]
    _cached_fingerprint = f"AGRI-{p1}-{p2}-{p3}-{p4}"
    return _cached_fingerprint
