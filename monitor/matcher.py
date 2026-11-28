import re
import unicodedata


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def contains(text: str, phrase: str) -> bool:
    phrase = normalize(phrase)
    return bool(phrase and re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text))


def match_games(text: str, games: list[dict]) -> list[dict]:
    normalized = normalize(text)
    # Import local para manter a normalização compartilhada sem duplicar regras.
    from .product_filter import is_game_product

    return [game for game in games if (
        any(contains(normalized, alias) for alias in game["aliases"])
        or (contains(normalized, game["term"]) and any(contains(normalized, c) for c in game["context"]))
    ) and is_game_product(text, game)]
