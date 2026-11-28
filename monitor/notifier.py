import asyncio
import logging
import time
from telethon.errors import FloodWaitError


class Notifier:
    def __init__(self, client, storage, counters):
        self.client = client
        self.storage = storage
        self.counters = counters
        self.lock = asyncio.Lock()
        self.retry_after = 0.0

    async def retry(self):
        async with self.lock:
            if time.monotonic() < self.retry_after:
                return
            for row in self.storage.unsent():
                key = (row["chat_id"], row["message_id"], row["game_id"])
                try:
                    await self.client.send_message("me", row["payload"], parse_mode=None)
                except FloodWaitError as exc:
                    self.storage.mark(key, "failed", "FloodWaitError")
                    self.retry_after = time.monotonic() + exc.seconds
                    logging.warning("Telegram solicitou espera de %s segundos", exc.seconds)
                    break
                except Exception as exc:
                    self.storage.mark(key, "failed", type(exc).__name__)
                    self.retry_after = time.monotonic() + 60
                    logging.warning("Envio falhou (%s); nova tentativa posterior", type(exc).__name__)
                    break
                else:
                    self.storage.mark(key, "sent")
                    self.counters["alertas"] += 1

    async def retry_loop(self):
        while True:
            await self.retry()
            await asyncio.sleep(60)
