import sqlite3
from contextlib import closing
from . import config

def _run(sql, args=()):
    with closing(sqlite3.connect(config.DB)) as con, con:
        return con.execute(sql, args).fetchall()

def init():
    _run("CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, role TEXT, "
         "content TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP)")

def save(role, content):
    _run("INSERT INTO messages(role, content) VALUES(?, ?)", (role, content))

def history(limit=20):
    rows = _run("SELECT role, content FROM messages ORDER BY id DESC LIMIT ?", (limit,))
    return [{"role": r, "content": c} for r, c in reversed(rows)]
