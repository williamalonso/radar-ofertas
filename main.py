import asyncio
import logging
import os
from pathlib import Path
from decimal import Decimal, InvalidOperation

from dotenv import load_dotenv
from monitor.config import load_config
from monitor.storage import Storage
from monitor.telegram_client import run

ROOT = Path(__file__).resolve().parent


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv(ROOT / ".env")
    try:
        config = load_config(ROOT / "config.json")
        api_id = int(os.environ.get("TELEGRAM_API_ID", ""))
        api_hash = os.environ.get("TELEGRAM_API_HASH", "").strip()
        if api_id <= 0 or not api_hash:
            raise ValueError("Preencha TELEGRAM_API_ID e TELEGRAM_API_HASH no arquivo .env")
        session = Path(os.environ.get("TELEGRAM_SESSION_PATH") or "data/telegram").expanduser()
        if not session.is_absolute():
            session = ROOT / session
        session.parent.mkdir(parents=True, exist_ok=True)
        try:
            history_hours = float(os.environ.get("HISTORY_HOURS", "24"))
            if not 0 < history_hours <= 8760:
                raise ValueError
        except ValueError:
            raise ValueError("HISTORY_HOURS deve ser número maior que 0 e no máximo 8760")
        try:
            dualsense_max_price = Decimal(os.environ.get("DUALSENSE_MAX_PRICE", "350"))
            if not dualsense_max_price.is_finite() or dualsense_max_price <= 0:
                raise InvalidOperation
        except InvalidOperation:
            raise ValueError("DUALSENSE_MAX_PRICE deve ser valor maior que 0")
        storage = Storage(ROOT / "data" / "monitor.db")
        try:
            asyncio.run(run(api_id, api_hash, session, config, storage, history_hours, dualsense_max_price))
        finally:
            storage.close()
    except KeyboardInterrupt:
        logging.info("Monitor encerrado")
    except (ValueError, OSError) as exc:
        logging.error("Configuração inválida ou arquivo inacessível: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
