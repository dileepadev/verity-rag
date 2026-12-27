"""Redaction of personal data before anything is stored or traced (docs/design.md §15.2).

Regular expressions for the identifiers people paste into a question in Sri Lanka:
email addresses, phone numbers and national identity card (NIC) numbers. They don't
find names or addresses; the web app asks people not to enter those.
"""

import re

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("[email]", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    # Old NIC: 9 digits and V or X. New NIC: 12 digits that start with the birth year.
    ("[nic]", re.compile(r"(?<!\d)(?:\d{9}\s?[VvXx]|(?:19|20)\d{10})(?!\w)")),
    # 077.123.4567, (077) 123 4567, +94 (0)77 123 4567
    (
        "[phone]",
        re.compile(
            r"(?<![\w+.])(?:(?:\+94|0094)[\s.-]?\(0\)[\s.-]?\d{2}|\(0\d{2}\)|0\d{2})"
            r"[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)"
        ),
    ),
    # +94 77 123 4567, 0094771234567, 077-123 4567, 011 2 345 678
    ("[phone]", re.compile(r"(?<![\w+])(?:\+94|0094|0)(?:[\s-]?\d){9}(?!\d)")),
    # Any other international number.
    ("[phone]", re.compile(r"(?<!\w)\+\d(?:[\s-]?\d){7,14}(?!\d)")),
)


def redact(text: str) -> str:
    """The text with each identifier replaced by its kind, e.g. `[email]`."""
    for replacement, pattern in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
