import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from telethon.errors import FloodWaitError
from telethon.tl.types import Chat, User

from monitor.config import load_config
from monitor.notifier import Notifier
from monitor.storage import Storage
from monitor.telegram_client import MessageProcessor, recover_history

CONFIG = load_config(Path(__file__).resolve().parents[1] / "config.example.json")


class FakeMessage:
    def __init__(self, message_id, text, date, chat_id):
        self.id = message_id
        self.message = text
        self.date = date
        self.chat_id = chat_id

    def get_entities_text(self):
        return []


class FakeClient:
    def __init__(self, dialogs, histories):
        self.dialogs = dialogs
        self.histories = histories
        self.calls = []

    async def iter_dialogs(self):
        for entity in self.dialogs:
            yield SimpleNamespace(entity=entity)

    def iter_messages(self, chat, offset_id=0, wait_time=None):
        self.calls.append((chat.id, offset_id, wait_time))
        messages = self.histories.get(chat.id, [])

        async def iterate():
            for message in sorted(messages, key=lambda item: item.id, reverse=True):
                if message.id < offset_id:
                    continue
                yield message

        return iterate()


def group(chat_id, title):
    return Chat(id=chat_id, title=title, photo=None, participants_count=0, date=None, version=1)


def setup(tmp_path):
    storage = Storage(tmp_path / "history.sqlite")
    counters = {"alertas": 0, "recebidas": 0, "filtradas": 0, "correspondencias": 0}
    client = SimpleNamespace(send_message=AsyncMock())
    notifier = Notifier(client, storage, counters)
    processor = MessageProcessor(CONFIG, storage, notifier, counters)
    return storage, counters, client, notifier, processor


def test_history_window_chronology_and_restart_dedup(tmp_path):
    storage, counters, send_client, notifier, processor = setup(tmp_path)
    chat = group(10, "Grupo ofertas")
    now = datetime.now(timezone.utc)
    messages = [
        FakeMessage(1, "Wolverine PS5 por R$ 99", now - timedelta(hours=25), 10),
        FakeMessage(2, "Wolverine PS5 por R$ 100", now - timedelta(hours=2), 10),
        FakeMessage(3, "Ghost of Yōtei R$ 200", now - timedelta(hours=1), 10),
    ]
    fake = FakeClient([chat, User(id=99, is_self=True)], {10: messages})
    result = asyncio.run(recover_history(fake, processor, 24, notifier))
    assert result == {"groups": 1, "scanned": 2, "matched": 2, "inserted": 2, "sent": 2, "failures": 0}
    assert [call.args[1].splitlines()[0] for call in send_client.send_message.await_args_list] == [
        "Jogo: Marvel's Wolverine", "Jogo: Ghost of Yōtei",
    ]
    assert all("Detecção: histórico" in call.args[1] for call in send_client.send_message.await_args_list)

    # Restart with same SQLite rows: old offers stay sent and are not replayed.
    processor.history_complete = False
    result = asyncio.run(recover_history(fake, processor, 24, notifier))
    assert result["sent"] == 0
    assert send_client.send_message.await_count == 2
    storage.close()


def test_live_and_history_same_message_send_once(tmp_path):
    storage, counters, send_client, notifier, processor = setup(tmp_path)
    chat = group(10, "Grupo ofertas")
    message = FakeMessage(22, "Wolverine PS5 por R$ 99", datetime.now(timezone.utc), 10)
    asyncio.run(processor.process(message, chat, "tempo real"))
    fake = FakeClient([chat], {10: [message]})
    result = asyncio.run(recover_history(fake, processor, 24, notifier))
    assert result["matched"] == 1
    assert result["inserted"] == 0
    assert result["sent"] == 1
    assert send_client.send_message.await_count == 1
    assert "Detecção: tempo real" in send_client.send_message.await_args.args[1]
    storage.close()


def test_empty_history_old_messages_and_group_failure(tmp_path):
    storage, counters, _, notifier, processor = setup(tmp_path)
    failed = group(10, "Falha")
    empty = group(11, "Vazio")
    old = FakeMessage(1, "Wolverine PS5 R$ 99", datetime.now(timezone.utc) - timedelta(days=3), 12)
    good = group(12, "Grupo")
    fake = FakeClient([failed, empty, good], {11: [], 12: [old]})

    async def fail_messages(*args, **kwargs):
        raise OSError("offline")
        yield

    fake.iter_messages = lambda chat, **kwargs: fail_messages() if chat.id == 10 else FakeClient.iter_messages(fake, chat, **kwargs)
    result = asyncio.run(recover_history(fake, processor, 24, notifier))
    assert result["groups"] == 3
    assert result["scanned"] == 0
    assert result["matched"] == 0
    assert result["failures"] == 1
    assert send_client_count(notifier) == 0
    storage.close()


def send_client_count(notifier):
    return notifier.client.send_message.await_count


def test_floodwait_is_respected_and_history_resumes(tmp_path, monkeypatch):
    storage, _, _, notifier, processor = setup(tmp_path)
    chat = group(10, "Grupo")
    message = FakeMessage(5, "Wolverine PS5 R$ 99", datetime.now(timezone.utc), 10)
    fake = FakeClient([chat], {10: [message]})
    original = fake.iter_messages
    calls = 0

    def flood_once(entity, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            async def fail():
                raise FloodWaitError(request=None, capture=7)
                yield
            return fail()
        return original(entity, **kwargs)

    fake.iter_messages = flood_once
    waits = []

    async def record_wait(seconds):
        waits.append(seconds)

    monkeypatch.setattr("monitor.telegram_client.asyncio.sleep", record_wait)
    result = asyncio.run(recover_history(fake, processor, 24, notifier))
    assert waits == [7]
    assert calls == 2
    assert result["matched"] == 1
    storage.close()


def test_product_filter_applies_to_live_and_history(tmp_path):
    storage, _, send_client, notifier, processor = setup(tmp_path)
    chat = group(10, "Grupo")
    now = datetime.now(timezone.utc)
    accessory = "Controle Sem Fio Sony DualSense, Adamantium de Marvel's Wolverine Edição Limitada por R$ 486,68"
    offer = "Marvel's Wolverine PS5 + controle grátis"
    live_accessory = FakeMessage(1, accessory, now, 10)
    live_offer = FakeMessage(2, offer, now, 10)
    assert asyncio.run(processor.process(live_accessory, chat, "tempo real")) == 0
    assert asyncio.run(processor.process(live_offer, chat, "tempo real")) == 1
    history = FakeClient([chat], {10: [
        FakeMessage(3, accessory, now, 10),
        FakeMessage(4, offer, now, 10),
    ]})
    result = asyncio.run(recover_history(history, processor, 24, notifier))
    assert result["matched"] == 1
    assert result["inserted"] == 1
    assert send_client.send_message.await_count == 2
    assert all("Preço não identificado com segurança" in call.args[1]
               for call in send_client.send_message.await_args_list)
    storage.close()
