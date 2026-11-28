"""Regras conservadoras para distinguir produtos relacionados dos jogos."""
import re

from .matcher import normalize

# Termos de produto, não marcas isoladas ou palavras como "edição".
ACCESSORY = re.compile(
    r"\b(?:controles?|dualsense|joysticks?|gamepads?|capas?|skins?|"
    r"suportes?|headsets?|fones?|action figures?|bonecos?|estatuetas?|"
    r"figuras? colecionaveis?|colecionaveis?|camisetas?|camisas?|"
    r"livros?|quadrinhos?|hqs?|mangas?|posters?|canecas?|chaveiros?|"
    r"mochilas?|mousepads?|carregadores?|carregadoras?|bases? de carregamento|"
    r"adesivos?|cases?|protetores?|peliculas?)\b"
)
GAME_PRODUCT = re.compile(r"\b(?:jogos?|games?|midia fisica|midia digital|copia digital|disco|blu ray)\b")
BUNDLE_WITH_GAME = re.compile(r"(?:\+|\b(?:inclui|acompanha|junto com|na compra d[oa]))\s*(?:o\s+)?(?:jogo|game)\b")


def is_game_product(text: str, game: dict) -> bool:
    """Rejeita apenas quando há indício de que acessório é o produto principal.

    Na dúvida, mantém o alerta. A análise usa o título antes de URLs para evitar
    que referências posteriores a acessórios definam o produto anunciado.
    """
    text = re.sub(r"https?://\S+", " ", text, flags=re.IGNORECASE)
    normalized = normalize(text)
    product = ACCESSORY.search(normalized)
    if not product:
        return True

    term = normalize(game["term"])
    target = re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", normalized)
    if not target:
        return True

    # Pacotes que identificam explicitamente o jogo devem ser preservados,
    # inclusive quando o acessório aparece primeiro no título.
    if BUNDLE_WITH_GAME.search(normalized) or re.search(r"\+\s*(?:o\s+)?(?:jogo|game)\b", text.casefold()):
        return True

    game_product = GAME_PRODUCT.search(normalized)
    if product.start() < target.start():
        # "Jogo ... + controle ... Wolverine" ainda anuncia o jogo primeiro.
        if game_product and game_product.start() < product.start():
            return True
        return False

    # "Wolverine: controle DualSense" identifica o produto após o título.
    # Se a plataforma ou o jogo aparecem antes, o contexto é ambíguo: alertar.
    if re.search(r"\b(?:gratis|gratuito|gratuita|brinde)\b", normalized[product.end():]):
        return True
    if not game_product or game_product.start() > product.start():
        between = normalized[target.end():product.start()].strip()
        if not between or between in {"edicao", "edition", "colecao", "collection"}:
            return False
    return True
