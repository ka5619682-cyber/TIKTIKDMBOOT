"""Algerian mobile number extraction (05/06/07 + 8 digits, also +213 / 00213)."""
import re

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_CANDIDATE = re.compile(r"(?:\+|00)?[\d][\d\s.\-/]{7,18}\d")


def normalize_phone(raw: str) -> str | None:
    """Return the number as 0XXXXXXXXX (10 digits) or None if not a valid DZ mobile."""
    digits = re.sub(r"\D", "", raw.translate(_ARABIC_DIGITS))
    if digits.startswith("00213"):
        digits = "0" + digits[5:]
    elif digits.startswith("213"):
        digits = "0" + digits[3:]
    elif len(digits) == 9 and digits[0] in "567":
        digits = "0" + digits
    if re.fullmatch(r"0[567]\d{8}", digits):
        return digits
    return None


def extract_phones(text: str) -> list[str]:
    """All valid Algerian mobile numbers found in free text, in order, no duplicates."""
    text = text.translate(_ARABIC_DIGITS)
    found: list[str] = []
    for m in _CANDIDATE.finditer(text):
        num = normalize_phone(m.group(0))
        if num and num not in found:
            found.append(num)
    return found
