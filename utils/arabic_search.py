"""
Centralized Arabic Text Normalization for AgriStore Search
Handles common Arabic character variations (Hamza/Alef forms, Alef Maksura/Yaa,
Waw with Hamza, Tashkeel/diacritics, Tatweel, and repeated whitespace)
for search matching only, without altering stored or displayed product names.
"""
import re

# Arabic diacritics (Tashkeel) and Tatweel regex
_DIACRITICS_RE = re.compile(r"[\u0640\u064B-\u065F\u0670\u06D6-\u06ED]")

# Character translation table for Arabic search equivalence
_ARABIC_CHAR_MAP = str.maketrans({
    "أ": "ا",
    "إ": "ا",
    "آ": "ا",
    "ٱ": "ا",
    "ى": "ي",
    "ئ": "ي",
    "ؤ": "و",
    "ة": "ه",
})

_WHITESPACE_RE = re.compile(r"\s+")

# Dashes, dots and slashes are separators people type inconsistently in phone
# numbers and codes ("0100-123-4567" vs "0100 123 4567").
_SEPARATOR_RE = re.compile(r"[-_./\\|:,]+")


def normalize_arabic(text: str) -> str:
    """
    Normalizes an Arabic/mixed string for search comparison:
    1. Converts أ, إ, آ, ٱ -> ا
    2. Converts ى, ئ -> ي
    3. Converts ؤ -> و
    4. Converts ة -> ه
    5. Strips Arabic diacritics (Tashkeel) and Tatweel (ـ)
    6. Turns dashes, dots and slashes into spaces so "0100-123-4567" and
       "0100 123 4567" compare equal
    7. Collapses repeated whitespace and lowercases Latin characters
    """
    if not text:
        return ""
    s = str(text)
    s = _DIACRITICS_RE.sub("", s)
    s = s.translate(_ARABIC_CHAR_MAP)
    s = _SEPARATOR_RE.sub(" ", s)
    s = _WHITESPACE_RE.sub(" ", s).strip().lower()
    return s


def digits_only(text: str) -> str:
    """Keeps only the digits, so a phone matches however it was typed."""
    if not text:
        return ""
    s = str(text)
    out = []
    for ch in s:
        if "0" <= ch <= "9":
            out.append(ch)
        elif "\u0660" <= ch <= "\u0669":  # Arabic-Indic digits
            out.append(str(ord(ch) - 0x0660))
        elif "\u06f0" <= ch <= "\u06f9":  # Persian digits
            out.append(str(ord(ch) - 0x06F0))
    return "".join(out)


def matches_arabic_query(query: str, *fields: str) -> bool:
    """
    Returns True if the normalized query is a substring of any of the normalized fields.
    Multi-word queries match if all normalized query tokens appear in the combined fields.
    """
    norm_q = normalize_arabic(query)
    if not norm_q:
        return True
    combined = " ".join(normalize_arabic(f) for f in fields if f)
    if norm_q in combined:
        return True
    query_digits = digits_only(query)
    if len(query_digits) >= 3:
        for field in fields:
            if query_digits in digits_only(field):
                return True
    tokens = norm_q.split(" ")
    return all(tok in combined for tok in tokens)


_ARABIC_SORT_MAP = str.maketrans({
    "أ": "ا",
    "إ": "ا",
    "آ": "ا",
    "ٱ": "ا",
    "ؤ": "و",
    "ئ": "ي",
    "ى": "ي",
    "ة": "ه",
})


def _is_arabic_char(ch: str) -> bool:
    if not ch:
        return False
    cp = ord(ch)
    return (
        0x0600 <= cp <= 0x06FF
        or 0x0750 <= cp <= 0x077F
        or 0x08A0 <= cp <= 0x08FF
        or 0xFB50 <= cp <= 0xFDFF
        or 0xFE70 <= cp <= 0xFEFF
    )


def _is_english_char(ch: str) -> bool:
    if not ch:
        return False
    return ("A" <= ch <= "Z") or ("a" <= ch <= "z")


def arabic_sort_key(text: str) -> str:
    """
    Returns a deterministic string sort key that orders:
    1. Arabic-named items first (group '1'), sorted alphabetically in Arabic order
    2. English-named items second (group '2'), sorted alphabetically case-insensitively
    3. Other items third (group '3'), sorted consistently
    Ignores leading/trailing whitespace and handles common Arabic letter variations sensibly
    while preserving deterministic tie-breaking on the original stripped text.
    """
    raw = _WHITESPACE_RE.sub(" ", str(text or "")).strip()
    if not raw:
        return "3||"

    cleaned = _DIACRITICS_RE.sub("", raw).strip()
    first_ch = cleaned[0] if cleaned else raw[0]

    if _is_arabic_char(first_ch):
        group = "1"
        norm = cleaned.translate(_ARABIC_SORT_MAP).lower()
    elif _is_english_char(first_ch):
        group = "2"
        norm = cleaned.lower()
    else:
        group = "3"
        norm = cleaned.translate(_ARABIC_SORT_MAP).lower()

    return f"{group}|{norm}|{raw.lower()}|{raw}"


def product_sort_key(item) -> tuple:
    """
    Returns a deterministic tuple sort key for a product dict or product name string.
    """
    if isinstance(item, dict):
        name = item.get("name") or item.get("product_name") or ""
        pid = item.get("id") or item.get("product_id") or 0
        code = str(item.get("code") or item.get("product_code") or "")
        return (arabic_sort_key(name), int(pid) if str(pid).isdigit() else 0, code)
    return (arabic_sort_key(str(item or "")), 0, "")


def sort_products_alphabetically(products: list) -> list:
    """
    Returns a new list of products sorted alphabetically with Arabic names first,
    then English names, then other names, with deterministic tie-breaking.
    Does not mutate stored product names or IDs.
    """
    return sorted(products, key=product_sort_key)

