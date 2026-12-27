import pytest

from verity_rag.privacy import redact


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("write to kasun.p+hr@mail.example.lk please", "write to [email] please"),
        ("call 0771234567", "call [phone]"),
        ("call 077 123 4567 or 011-2345678", "call [phone] or [phone]"),
        ("call +94 77 123 4567.", "call [phone]."),
        ("call 0094771234567", "call [phone]"),
        ("call +44 20 7946 0958", "call [phone]"),
        ("call 077.123.4567 or (077) 123 4567", "call [phone] or [phone]"),
        ("call +94 (0)77 123 4567", "call [phone]"),
        ("my NIC is 853400937V", "my NIC is [nic]"),
        ("NIC 853400937 v, new 198534000937", "NIC [nic], new [nic]"),
    ],
)
def test_identifiers_are_replaced(text: str, expected: str) -> None:
    assert redact(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Rs. 30,000 a month from 1 January 2026",
        "Act No. 11 of 2025, section 3 (1)",
        "I earned 1200000 in 2024 and 2025",
        "14 days, 8 hours, 45 hours a week",
        "Gazette 2345/67 of 2023.08.14",
        "from 01.04.2025 to 31.12.2025",
        "from 01.04.2025-31.12.2025",
    ],
)
def test_law_and_amounts_stay_as_they_are(text: str) -> None:
    assert redact(text) == text
