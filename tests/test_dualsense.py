import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from telethon.tl.types import Chat

from monitor.config import load_config
from monitor.dualsense import extract_dualsense_price, match_dualsense
from monitor.matcher import match_games
from monitor.notifier import Notifier
from monitor.storage import Storage
from monitor.telegram_client import MessageProcessor, recover_history

CONFIG = load_config(Path(__file__).resolve().parents[1] / "config.example.json")
GAMES = CONFIG["games"]


@pytest.mark.parametrize("text", [
    "DualSense PS5 por R$ 299",
    "Dual Sense Midnight Black R$ 299,90",
    "Controle PS5 branco por 299,90 reais",
    "Controle sem fio PS5 Cosmic Red R$ 320",
    "Joystick PS5 Sony DualSense Starlight Blue R$ 349,99",
    "Controle Sony PlayStation 5 edição limitada R$ 299",
    "DualSense Wolverine Adamantium edição especial R$ 299",
])
def test_dualsense_names_colors_and_special_editions(text):
    assert match_dualsense(text, GAMES)


@pytest.mark.parametrize("text", [
    "DualSense Edge PS5 R$ 299",
    "Controle PS5 Logitech R$ 299",
    "Joystick PS5 Xbox R$ 299",
    "DualSense usado R$ 299",
    "Controle PS5 seminovo R$ 299",
    "DualSense recondicionado R$ 299",
    "Controle PS5 com defeito R$ 299",
    "DualSense para peças R$ 29",
    "Capa para controle PS5 R$ 29",
    "Cabo avulso para DualSense R$ 29",
    "Base de carregamento para DualSense R$ 29",
    "Botões de reposição para DualSense R$ 29",
])
def test_dualsense_excludes_edge_third_party_used_and_accessories(text):
    assert not match_dualsense(text, GAMES)


@pytest.mark.parametrize("text,expected", [
    ("DualSense PS5 R$ 299", Decimal("299")),
    ("DualSense PS5 por R$ 299,90", Decimal("299.90")),
    ("Controle PS5 por 299,90 reais", Decimal("299.90")),
])
def test_dualsense_brazilian_price_formats(text, expected):
    assert extract_dualsense_price(text) == expected


@pytest.mark.parametrize("text", [
    "Controle PS5, frete R$ 20",
    "DualSense PS5 R$ 50 de desconto",
    "Cupom de R$ 50 para DualSense",
    "Desconto de R$ 50 no controle DualSense",
    "DualSense em 10x de R$ 29,90",
    "DualSense R$ 329 + frete R$ 20",
    "DualSense preto R$ 329 ou branco R$ 339",
    "DualSense PS5 sem preço informado",
])
def test_dualsense_rejects_unreliable_prices(text):
    assert extract_dualsense_price(text) is None


def processor(tmp_path, max_price=Decimal("350")):
    storage = Storage(tmp_path / "dualsense.sqlite")
    client = SimpleNamespace(send_message=AsyncMock())
    counters = {"alertas": 0, "correspondencias": 0, "recebidas": 0, "filtradas": 0}
    notifier = Notifier(client, storage, counters)
    return storage, client, MessageProcessor(CONFIG, storage, notifier, counters, max_price)


@pytest.mark.parametrize("amount,expected", [("349,99", 1), ("350", 0), ("350,01", 0)])
def test_dualsense_strict_price_limit(tmp_path, amount, expected):
    storage, _, target = processor(tmp_path)
    message = SimpleNamespace(message=f"Controle DualSense PS5 por R$ {amount}")
    assert len(target.candidates(message.message)) == expected
    storage.close()


def test_dualsense_limit_is_configurable(tmp_path):
    storage, _, target = processor(tmp_path, Decimal("400"))
    assert len(target.candidates("DualSense PS5 R$ 399")) == 1
    storage.close()


def test_wolverine_dualsense_486_68_is_not_game_or_controller_offer(tmp_path):
    text = "Controle Sem Fio Sony DualSense, Adamantium de Marvel's Wolverine Edição Limitada por R$ 486,68"
    storage, _, target = processor(tmp_path)
    assert match_games(text, GAMES) == []
    assert match_dualsense(text, GAMES)
    assert extract_dualsense_price(text) == Decimal("486.68")
    assert target.candidates(text) == []
    storage.close()


def test_controller_game_bundle_stays_in_game_category(tmp_path):
    text = "Bundle controle DualSense + jogo Ghost of Yōtei PS5 por R$ 299"
    storage, _, target = processor(tmp_path)
    assert [candidate[0]["id"] for candidate in target.candidates(text)] == ["ghost-of-yotei"]
    storage.close()


def test_dualsense_alert_category_and_sqlite_dedup(tmp_path):
    storage, client, target = processor(tmp_path)
    chat = SimpleNamespace(id=12, title="Grupo PS5", username="grupo_publico")
    message = SimpleNamespace(
        id=44, chat_id=12, message="DualSense Galactic Purple PS5 por R$ 299,90",
        date=datetime.now(timezone.utc), get_entities_text=lambda: [],
    )
    target.history_complete = True
    assert asyncio.run(target.process(message, chat, "tempo real")) == 1
    assert asyncio.run(target.process(message, chat, "tempo real")) == 0
    assert client.send_message.await_count == 1
    alert = client.send_message.await_args.args[1]
    assert "Categoria: Controle DualSense" in alert
    assert "Preço mencionado: R$ 299,90" in alert
    assert "Origem: Grupo PS5" in alert
    assert "https://t.me/grupo_publico/44" in alert
    assert message.message in alert
    storage.close()

    # Reopening the same SQLite file does not replay an already-sent offer.
    reopened = Storage(tmp_path / "dualsense.sqlite")
    second_client = SimpleNamespace(send_message=AsyncMock())
    counters = {"alertas": 0, "correspondencias": 0, "recebidas": 0, "filtradas": 0}
    second = MessageProcessor(CONFIG, reopened, Notifier(second_client, reopened, counters), counters)
    assert asyncio.run(second.process(message, chat, "tempo real")) == 0
    assert second_client.send_message.await_count == 0
    reopened.close()


def test_history_sends_only_eligible_dualsense_offer(tmp_path):
    storage, send_client, target = processor(tmp_path)
    chat = Chat(id=10, title="Grupo ofertas", photo=None, participants_count=0, date=None, version=1)
    now = datetime.now(timezone.utc)

    class Message:
        def __init__(self, message_id, text):
            self.id = message_id
            self.chat_id = 10
            self.message = text
            self.date = now

        def get_entities_text(self):
            return []

    class Client:
        async def iter_dialogs(self):
            yield SimpleNamespace(entity=chat)

        def iter_messages(self, entity, **kwargs):
            async def messages():
                yield Message(2, "DualSense Wolverine edição limitada PS5 R$ 486,68")
                yield Message(1, "DualSense Starlight Blue PS5 R$ 299,90")
            return messages()

    result = asyncio.run(recover_history(Client(), target, 24, target.notifier))
    assert result["matched"] == 1
    assert result["sent"] == 1
    assert send_client.send_message.await_count == 1
    assert "Categoria: Controle DualSense" in send_client.send_message.await_args.args[1]
    assert "R$ 299,90" in send_client.send_message.await_args.args[1]
    storage.close()
