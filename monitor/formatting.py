import re
from datetime import datetime
from decimal import Decimal

URL = re.compile(r'https?://[^\s<>"\']+', re.I)
USERNAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{3,31}$")


def extract_urls(text: str, embedded=()) -> list[str]:
    urls = [m.group(0).rstrip('.,;:!?)]}') for m in URL.finditer(text)]
    urls.extend(url for url in embedded if isinstance(url, str) and re.match(r'^https?://', url, re.I))
    return list(dict.fromkeys(urls))


def permalink(username, message_id):
    if username and USERNAME.fullmatch(username) and isinstance(message_id, int) and message_id > 0:
        return f"https://t.me/{username}/{message_id}"
    return None


def format_alert(game, text, chat, price: Decimal | None, urls, link, timestamp: datetime, limit: int, source="tempo real", item_label="Jogo"):
    summary = text if len(text) <= limit else text[:limit].rstrip() + "…"
    value = f"R$ {price:.2f}".replace(".", ",") if price is not None else "Preço não identificado com segurança"
    # Reserve space for the source link and avoid emitting truncated URLs.
    selected = []
    remaining = 800
    for url in urls:
        if len(url) + 1 <= remaining:
            selected.append(url)
            remaining -= len(url) + 1
    url_text = "\n".join(selected) or "Nenhuma"
    prefix = (f"{item_label}: {game[:200]}\nOrigem: {chat[:200]}\nDetecção: {source}\nPreço mencionado: {value}\n"
              f"Data local: {timestamp.astimezone():%d/%m/%Y %H:%M:%S %Z}\nMensagem:\n")
    suffix = f"\nURLs: {url_text}\nLink da mensagem: {link or 'Link da mensagem indisponível'}"
    available = max(0, 4096 - len(prefix) - len(suffix))
    if len(summary) > available:
        summary = summary[:max(0, available - 1)] + "…" if available else ""
    return prefix + summary + suffix
