import json
from pathlib import Path


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as file:
        config = json.load(file)
    games = config.get("games")
    if not isinstance(games, list) or not games:
        raise ValueError("config.json precisa conter uma lista games não vazia")
    ids = set()
    for game in games:
        if not isinstance(game, dict) or not all(isinstance(game.get(k), str) and game[k].strip() for k in ("id", "name", "term")):
            raise ValueError("Cada jogo precisa de id, name e term")
        if game["id"] in ids:
            raise ValueError("IDs de jogos devem ser únicos")
        ids.add(game["id"])
        for key in ("aliases", "context"):
            if not isinstance(game.get(key), list) or not all(isinstance(x, str) and x.strip() for x in game[key]):
                raise ValueError(f"{key} deve ser uma lista de textos não vazios")
    if type(config.get("max_message_chars")) is not int or not 1 <= config["max_message_chars"] <= 3000:
        raise ValueError("max_message_chars deve estar entre 1 e 3000")
    if type(config.get("alert_without_price")) is not bool:
        raise ValueError("alert_without_price deve ser booleano")
    if "scan_history_on_start" in config and type(config["scan_history_on_start"]) is not bool:
        raise ValueError("scan_history_on_start deve ser booleano")
    return config
