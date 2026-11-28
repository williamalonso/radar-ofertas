import sqlite3
from pathlib import Path


class Storage:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS alerts (
            chat_id INTEGER NOT NULL, message_id INTEGER NOT NULL, game_id TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            status TEXT NOT NULL CHECK(status IN ('pending', 'sent', 'failed')),
            price TEXT, error TEXT, payload TEXT NOT NULL,
            PRIMARY KEY(chat_id, message_id, game_id))""")
        self.db.commit()

    def add(self, chat_id, message_id, game_id, created_at, price, payload):
        with self.db:
            cur = self.db.execute("INSERT OR IGNORE INTO alerts (chat_id,message_id,game_id,created_at,status,price,payload) VALUES (?,?,?,?, 'pending',?,?)", (chat_id, message_id, game_id, created_at, price, payload))
            return cur.rowcount == 1

    def mark(self, key, status, error=None):
        with self.db:
            self.db.execute("UPDATE alerts SET status=?, error=?, updated_at=CURRENT_TIMESTAMP WHERE chat_id=? AND message_id=? AND game_id=?", (status, error, *key))

    def unsent(self):
        return self.db.execute("SELECT * FROM alerts WHERE status IN ('pending','failed') ORDER BY rowid").fetchall()

    def close(self):
        self.db.close()
