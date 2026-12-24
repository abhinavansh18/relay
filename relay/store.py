import os, sqlite3, secrets, time
from contextlib import contextmanager
from . import digest


@contextmanager
def database():
    db = sqlite3.connect(os.getenv("RELAY_DB", "relay.db"), timeout=10)
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    with database() as db:
        db.executescript("""
  PRAGMA journal_mode=WAL;
  CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,name TEXT,expires INTEGER);
  CREATE TABLE IF NOT EXISTS blocks(hash TEXT PRIMARY KEY,data BLOB NOT NULL);
  CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,name TEXT,manifest TEXT,sha TEXT,done INTEGER DEFAULT 0);
  """)


def pair(name, days):
    token = secrets.token_urlsafe(32)
    with database() as db:
        db.execute(
            "INSERT INTO devices VALUES(?,?,?)",
            (digest(token.encode()), name, int(time.time()) + days * 86400),
        )
    return token


def valid(db, key):
    return db.execute(
        "SELECT 1 FROM devices WHERE id=? AND expires>?",
        (digest(key.encode()), time.time()),
    ).fetchone()


def revoke(device):
    with database() as db:
        return db.execute("DELETE FROM devices WHERE id=?", (device,)).rowcount
