import re
from decimal import Decimal, InvalidOperation

# Reject ambiguity rather than guess which amount is payable.
AMOUNT = r"(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?"
PRICE = re.compile(rf"(?<![\w\d])(?:r\$\s*({AMOUNT})|({AMOUNT})\s*reais\b|por\s+(?:r\$\s*)?({AMOUNT}))(?!\w|[.,]\d)", re.I)
RISK = re.compile(r"%|\b(?:parcel\w*|cashback|riscad\w*|de\s+r\$|\d+\s*[x×]\s*(?:de\s*)?(?:r\$\s*)?\d+|sem juros)\b|[~\u0336]", re.I)


def extract_price(text: str) -> Decimal | None:
    if RISK.search(text):
        return None
    matches = list(PRICE.finditer(text))
    if len(matches) != 1:
        return None
    raw = next(value for value in matches[0].groups() if value is not None)
    try:
        return Decimal(raw.replace(".", "").replace(",", "."))
    except InvalidOperation:
        return None
