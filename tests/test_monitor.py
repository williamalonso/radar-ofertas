import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from telethon.errors import FloodWaitError
from telethon.tl.types import Channel, Chat, User

from monitor.config import load_config
from monitor.formatting import extract_urls, format_alert, permalink
from monitor.matcher import match_games
from monitor.notifier import Notifier
from monitor.price_parser import extract_price
from monitor.storage import Storage
from monitor.telegram_client import is_group_or_channel

CONFIG = load_config(Path(__file__).resolve().parents[1] / "config.example.json")


@pytest.mark.parametrize("text,ids,price", [
    ("Marvel’s Wolverine para PS5 por R$ 99", ["wolverine"], Decimal("99")),
    ("WOLVERINE PS5 R$99,90", ["wolverine"], Decimal("99.90")),
    ("Ghost of Yōtei em promoção", ["ghost-of-yotei"], None),
    ("ghost of yotei", ["ghost-of-yotei"], None),
    ("Marvel Studios anuncia filme", [], None),
    ("Ghost of Tsushima PS5", [], None),
    ("wolverine animal selvagem", [], None),
    ("Wolverine PS5 e Ghost of Yōtei", ["wolverine", "ghost-of-yotei"], None),
    ("superwolverine PS5", [], None),
])
def test_matching_and_price(text, ids, price):
    assert [x["id"] for x in match_games(text, CONFIG["games"])] == ids
    assert extract_price(text) == price


@pytest.mark.parametrize("text", ["10x de R$ 99", "R$ 99 com 10% desconto", "de R$ 199 por R$ 99", "R$ 99 e R$ 150", "R$ 99 com cashback", "R$ 99 em parcelas"])
def test_ambiguous_price(text):
    assert extract_price(text) is None


@pytest.mark.parametrize("text,expected", [("99 reais", "99"), ("por 99,90", "99.90"), ("R$ 1.299,90", "1299.90"), ("por R$ 99.", "99")])
def test_prices(text, expected):
    assert extract_price(text) == Decimal(expected)


def test_links_and_formatting():
    urls = extract_urls("Veja https://loja.example/jogo.", ["https://embedded.example/x"])
    result = format_alert("Jogo", "Veja oferta", "Grupo", None, urls, permalink("grupo_publico", 123), datetime.now(timezone.utc), 700)
    assert "https://loja.example/jogo" in result
    assert "https://embedded.example/x" in result
    assert "https://t.me/grupo_publico/123" in result
    assert "Preço não identificado com segurança" in result
    assert permalink("inválido!", 12) is None


def test_chat_types():
    assert is_group_or_channel(Chat(id=1, title="Grupo", photo=None, participants_count=0, date=None, version=1))
    assert is_group_or_channel(Channel(id=1, title="Canal", photo=None, date=None))
    assert not is_group_or_channel(User(id=1, is_self=True))
    assert not is_group_or_channel(User(id=2, bot=True))


def test_storage_retry_and_dedup(tmp_path):
    storage = Storage(tmp_path / "db.sqlite")
    key = (1, 2, "wolverine")
    assert storage.add(*key, "2026-01-01", "99", "alerta")
    assert not storage.add(*key, "2026-01-01", "99", "alerta")
    client = type("Client", (), {})()
    client.send_message = AsyncMock(side_effect=[OSError("offline"), None])
    counters = {"alertas": 0}
    notifier = Notifier(client, storage, counters)
    asyncio.run(notifier.retry())
    assert storage.unsent()[0]["status"] == "failed"
    storage.close()
    storage = Storage(tmp_path / "db.sqlite")
    notifier.storage = storage
    notifier.retry_after = 0
    asyncio.run(notifier.retry())
    assert not storage.unsent()
    assert not storage.add(*key, "2026-01-01", "99", "alerta")
    assert storage.add(3, 2, "wolverine", "2026-01-01", None, "outra origem")
    assert counters["alertas"] == 1
    storage.close()


def test_floodwait_delays_retry(tmp_path):
    storage = Storage(tmp_path / "db.sqlite")
    storage.add(1, 2, "game", "2026-01-01", None, "alerta")
    client = type("Client", (), {})()
    client.send_message = AsyncMock(side_effect=FloodWaitError(request=None, capture=10))
    notifier = Notifier(client, storage, {"alertas": 0})
    asyncio.run(notifier.retry())
    asyncio.run(notifier.retry())
    assert client.send_message.await_count == 1
    assert storage.unsent()[0]["status"] == "failed"
    storage.close()
