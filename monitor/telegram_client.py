import asyncio
import logging
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from telethon import TelegramClient, events
from telethon.errors import FloodWaitError
from telethon.tl.types import Channel, Chat, MessageEntityTextUrl, MessageEntityUrl

from .formatting import extract_urls, format_alert, permalink
from .dualsense import extract_dualsense_price, match_dualsense
from .matcher import match_games
from .notifier import Notifier
from .price_parser import extract_price


def is_group_or_channel(chat):
    return isinstance(chat, (Chat, Channel))


class MessageProcessor:
    def __init__(self, config, storage, notifier, counters, dualsense_max_price=Decimal("350")):
        self.config = config
        self.storage = storage
        self.notifier = notifier
        self.counters = counters
        self.dualsense_max_price = Decimal(str(dualsense_max_price))
        self.lock = asyncio.Lock()
        self.history_complete = False

    def candidates(self, text):
        candidates = []
        game_price = extract_price(text)
        for game in match_games(text, self.config["games"]):
            if game_price is not None or self.config["alert_without_price"]:
                candidates.append((game, game_price, "Jogo"))

        if match_dualsense(text, self.config["games"]):
            price = extract_dualsense_price(text)
            if price is not None and price < self.dualsense_max_price:
                candidates.append(({"id": "dualsense", "name": "Controle DualSense"}, price, "Categoria"))
        return candidates

    async def process(self, message, chat, source):
        text = getattr(message, "message", None) or getattr(message, "raw_text", None) or ""
        candidates = self.candidates(text)
        if not candidates:
            return 0

        embedded = []
        get_entities_text = getattr(message, "get_entities_text", None)
        if get_entities_text:
            for entity, value in get_entities_text():
                if isinstance(entity, MessageEntityTextUrl):
                    embedded.append(entity.url)
                elif isinstance(entity, MessageEntityUrl):
                    embedded.append(value)
        urls = extract_urls(text, embedded)
        timestamp = getattr(message, "date", None) or datetime.now(timezone.utc)
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        timestamp = timestamp.astimezone()
        chat_id = getattr(message, "chat_id", None) or getattr(chat, "id", None)
        message_id = getattr(message, "id", None)
        link = permalink(getattr(chat, "username", None), message_id)
        inserted = 0
        async with self.lock:
            for game, price, item_label in candidates:
                payload = format_alert(
                    game["name"], text, getattr(chat, "title", "Origem desconhecida"),
                    price, urls, link, timestamp, self.config["max_message_chars"], source, item_label,
                )
                added = self.storage.add(
                    chat_id, message_id, game["id"], timestamp.isoformat(),
                    str(price) if price is not None else None, payload,
                )
                inserted += int(added)
                if added:
                    self.counters["correspondencias"] += 1
        if source == "tempo real" and self.history_complete and inserted:
            await self.notifier.retry()
        return inserted

    async def process_event(self, event):
        self.counters["recebidas"] += 1
        try:
            if event.is_private:
                self.counters["filtradas"] += 1
                return
            chat = await event.get_chat()
            if not is_group_or_channel(chat):
                self.counters["filtradas"] += 1
                return
            inserted = await self.process(event.message, chat, "tempo real")
            if not inserted:
                self.counters["filtradas"] += 1
        except Exception as exc:
            logging.warning("Falha ao processar evento (%s)", type(exc).__name__)
        if self.counters["recebidas"] % 100 == 0:
            logging.info(
                "Tempo real: recebidas=%d filtradas=%d correspondências=%d alertas=%d",
                self.counters["recebidas"], self.counters["filtradas"],
                self.counters["correspondencias"], self.counters["alertas"],
            )


async def recover_history(client, processor, history_hours, notifier):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=history_hours)
    started = time.monotonic()
    last_report = started
    groups = scanned = matched = found = 0
    failures = 0
    sent_before = processor.counters["alertas"]
    pending = []
    pending_keys = set()
    logging.info("Recuperação de histórico iniciada: últimas %s horas", history_hours)

    async for dialog in client.iter_dialogs():
        chat = dialog.entity
        if not is_group_or_channel(chat):
            continue
        groups += 1
        last_id = 0
        flood_retries = 0
        older_found = False
        try:
            while True:
                try:
                    async for message in client.iter_messages(
                        chat, offset_id=last_id, wait_time=1,
                    ):
                        stamp = getattr(message, "date", None)
                        if stamp is None:
                            continue
                        if stamp.tzinfo is None:
                            stamp = stamp.replace(tzinfo=timezone.utc)
                        if stamp.astimezone(timezone.utc) < cutoff:
                            older_found = True
                            break
                        last_id = message.id
                        scanned += 1
                        text = getattr(message, "message", None) or ""
                        candidates = processor.candidates(text)
                        key = (chat.id, message.id)
                        if candidates and key not in pending_keys:
                            found += len(candidates)
                            pending.append((stamp.astimezone(timezone.utc), message, chat))
                            pending_keys.add(key)
                        now = time.monotonic()
                        if scanned % 500 == 0 or now - last_report >= 30:
                            logging.info(
                                "Histórico em andamento: grupos=%d mensagens=%d correspondências=%d",
                                groups, scanned, found,
                            )
                            last_report = now
                    if older_found or not last_id:
                        break
                    # iter_messages exhausts history when it ends normally.
                    break
                except FloodWaitError as exc:
                    flood_retries += 1
                    logging.warning("FloodWait de %s segundos; aguardando antes de retomar histórico", exc.seconds)
                    await asyncio.sleep(exc.seconds)
                    if flood_retries >= 3:
                        failures += 1
                        logging.warning("Grupo %s excedeu tentativas de FloodWait; seguindo", getattr(chat, "title", chat.id))
                        break
                    # Resume from last message ID; inserts make a repeated page harmless.
                except Exception as exc:
                    failures += 1
                    logging.warning("Falha no histórico do grupo %s (%s); seguindo", getattr(chat, "title", chat.id), type(exc).__name__)
                    break
        except Exception as exc:
            failures += 1
            logging.warning("Falha ao consultar grupo %s (%s); seguindo", getattr(chat, "title", chat.id), type(exc).__name__)

    for _, message, chat in sorted(pending, key=lambda item: item[0]):
        matched += await processor.process(message, chat, "histórico")
    processor.history_complete = True
    await notifier.retry()
    sent = processor.counters["alertas"] - sent_before
    logging.info(
        "Recuperação concluída: grupos=%d mensagens=%d correspondências=%d alertas_enviados=%d falhas=%d duração=%.1fs",
        groups, scanned, found, sent, failures, time.monotonic() - started,
    )
    return {"groups": groups, "scanned": scanned, "matched": found, "inserted": matched, "sent": sent, "failures": failures}


async def run(api_id, api_hash, session_path, config, storage, history_hours=24, dualsense_max_price=Decimal("350")):
    counters = Counter(recebidas=0, filtradas=0, correspondencias=0, alertas=0)
    client = TelegramClient(
        str(session_path), api_id, api_hash, flood_sleep_threshold=0,
        connection_retries=None, retry_delay=5, auto_reconnect=True,
    )
    notifier = Notifier(client, storage, counters)
    processor = MessageProcessor(config, storage, notifier, counters, dualsense_max_price)

    @client.on(events.NewMessage())
    async def on_message(event):
        await processor.process_event(event)

    retry_task = None
    try:
        await client.start()
        logging.info("Telegram conectado; listener ativo durante recuperação")
        await recover_history(client, processor, history_hours, notifier)
        retry_task = asyncio.create_task(notifier.retry_loop())
        logging.info("Monitorando mensagens novas em grupos/canais")
        await client.run_until_disconnected()
    finally:
        if retry_task:
            retry_task.cancel()
            await asyncio.gather(retry_task, return_exceptions=True)
        await client.disconnect()
