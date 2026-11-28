from pathlib import Path

import pytest

from monitor.config import load_config
from monitor.matcher import match_games

GAMES = load_config(Path(__file__).resolve().parents[1] / "config.example.json")["games"]


def ids(text):
    return [game["id"] for game in match_games(text, GAMES)]


@pytest.mark.parametrize("text", [
    "Controle Sem Fio Sony DualSense, Adamantium de Marvel's Wolverine Edição Limitada por R$ 486,68",
    "Controle DualSense Ghost of Yōtei edição limitada para PS5",
    "Joystick Wolverine PS5", "Capa para Ghost of Yotei PS5",
    "Skin Marvel's Wolverine", "Suporte Ghost of Yotei para PS5",
    "Headset Marvel's Wolverine", "Action figure Ghost of Yotei",
    "Boneco Marvel's Wolverine", "Camiseta Ghost of Yotei",
    "Livro Marvel's Wolverine", "Quadrinho Marvel's Wolverine",
    "Marvel's Wolverine - controle DualSense edição limitada",
    "OFERTA: chaveiro do Ghost of Yotei",
    "Controle do jogo Marvel's Wolverine + cabo USB",
])
def test_accessories_are_rejected(text):
    assert ids(text) == []


@pytest.mark.parametrize("text,expected", [
    ("Marvel's Wolverine PS5 + controle grátis", "wolverine"),
    ("Controle grátis na compra do jogo Marvel's Wolverine PS5", "wolverine"),
    ("Bundle controle DualSense + jogo Ghost of Yōtei PS5", "ghost-of-yotei"),
    ("Marvel's Wolverine mídia física PS5", "wolverine"),
    ("Ghost of Yotei mídia digital", "ghost-of-yotei"),
    ("Pré-venda Ghost of Yōtei edição especial", "ghost-of-yotei"),
    ("WOLVERINE PS5 EDIÇÃO LIMITADA", "wolverine"),
    ("ghost of yotei", "ghost-of-yotei"),
    ("Marvel's Wolverine PS5: funciona com controle DualSense", "wolverine"),
    ("Ghost of Yōtei para PS5: inclui skin para o personagem", "ghost-of-yotei"),
])
def test_game_and_ambiguous_offers_remain(text, expected):
    assert ids(text) == [expected]
