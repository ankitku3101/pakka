"""Grounding check (SPEC §5 rule 3): every number in a reply must come from what the model was
given (its prompt and the tool-result facts), never from the model itself."""

import re
from datetime import datetime
from decimal import Decimal

from pakka.policy.rules import in_ist

# 1001, 499.50, 1,29,900. \d on purpose: Devanagari digits in a Hindi reply are checked too
NUMBER = re.compile(r"\d+(?:,\d{2,3}(?!\d))*(?:\.\d+)?")
PAISE = re.compile(r'_paise":\s*(\d+)')
ISO_DATETIME = re.compile(r"\d{4}-\d{2}-\d{2}T[\d:.]+(?:Z|[+-]\d{2}:\d{2})")


def value(number: str) -> Decimal:
    return Decimal(number.replace(",", ""))  # Decimal reads Devanagari digits as 0-9


def ungrounded_numbers(reply: str, source: str) -> list[str]:
    """Numbers in `reply` (as written there) that `source` doesn't back. Empty means grounded.

    shortcut: numbers spelled as words ("paanch sau") aren't caught; add a words-to-digits
    pass if evals show the model writing them.
    """
    allowed = {value(n) for n in NUMBER.findall(source)}
    # amounts are said in ₹
    allowed |= {Decimal(p) / 100 for p in PAISE.findall(source)}
    for stamp in ISO_DATETIME.findall(source):  # tools give UTC; the caller hears IST
        t = in_ist(datetime.fromisoformat(stamp))
        parts = (t.year, t.month, t.day, t.hour, t.hour % 12 or 12, t.minute)
        allowed |= {Decimal(p) for p in parts}
    return [n for n in NUMBER.findall(reply) if value(n) not in allowed]
