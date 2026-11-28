import re
from decimal import Decimal

from .matcher import normalize
from .price_parser import PRICE, RISK

CONTROL = re.compile(
    r"\b(?:dual\s*sense|controle\w*(?:\s+sem\s+fio)?|joystick\w*|gamepad\w*)\b"
    r"(?:\s+.{0,35})?\b(?:ps5|playstation\s*5)\b|"
    r"\b(?:ps5|playstation\s*5)\b(?:\s+.{0,35})?\b(?:dual\s*sense|controle\w*|joystick\w*|gamepad\w*)\b",
)
DUALSENSE = re.compile(r"\bdual\s*sense\b")
EDGE = re.compile(r"\b(?:dual\s*sense|controle\w*)\s+edge\b")
USED_OR_DAMAGED = re.compile(
    r"\b(?:usad\w*|seminov\w*|recondicionad\w*|refurbished|defeit\w*|"
    r"avariad\w*|danificad\w*|quebrad\w*|para\s+pecas|pecas\s+de\s+reposicao)\b"
)
THIRD_PARTY = re.compile(
    r"\b(?:xbox|logitech|razer|nacon|pdp|victrix|scuf|hori|power\s*a|"
    r"gamesir|8bitdo|ipega|dobe|flydigi|knup|multilaser|gen[eé]rico)\b"
)
ACCESSORY = re.compile(
    r"\b(?:capa|case|skin|grip|thumb\s*grips?|cabo|carregador\w*|"
    r"base\s+de\s+carregamento|dock|suporte|bolsa|estojo|pel[ií]cula|"
    r"bot[oõ]es?|gatilhos?|anal[oó]gicos?|sticks?|pe[cç]as?|shell|faceplate)\b"
)
NON_PRODUCT_PRICE = re.compile(
    r"\b(?:frete|cupom|desconto|economize|cashback|parcela\w*|entrada)\b",
    re.I,
)
POSTFIX_DISCOUNT_VALUE = re.compile(r"\bde\s+(?:frete|cupom|desconto|entrada|cashback)\b", re.I)
SEPARATOR = re.compile(r"[,;|\n]")


def match_dualsense(text: str, games: list[dict]) -> bool:
    normalized = normalize(text)
    control = CONTROL.search(normalized) or DUALSENSE.search(normalized)
    if not control:
        return False
    if EDGE.search(normalized) or USED_OR_DAMAGED.search(normalized) or THIRD_PARTY.search(normalized):
        return False

    accessory = ACCESSORY.search(normalized)
    if accessory and accessory.start() < control.start():
        return False
    if re.search(r"\b(?:avulso|somente\s+(?:a\s+)?(?:capa|cabo|peca|botao|gatilho))\b", normalized):
        return False

    # Messages already classified as game offers stay in that category.
    from .matcher import match_games

    if match_games(text, games):
        return False
    return True


def extract_dualsense_price(text: str) -> Decimal | None:
    """Return only one unambiguous item price, excluding freight/coupon amounts."""
    if RISK.search(text):
        return None
    matches = list(PRICE.finditer(text))
    if len(matches) != 1:
        return None

    match = matches[0]
    # Ignore amounts introduced as freight, coupon, discount, installment or savings.
    previous_separator = max((item.end() for item in SEPARATOR.finditer(text[:match.start()])), default=0)
    context = text[previous_separator:match.start()]
    if NON_PRODUCT_PRICE.search(context):
        return None
    next_separator = SEPARATOR.search(text, match.end())
    suffix = text[match.end():next_separator.start() if next_separator else len(text)]
    if POSTFIX_DISCOUNT_VALUE.search(suffix):
        return None

    raw = next(value for value in match.groups() if value is not None)
    try:
        return Decimal(raw.replace(".", "").replace(",", "."))
    except Exception:
        return None
