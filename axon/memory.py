import sqlite3
from contextlib import contextmanager
from . import config

DB = config.DATA / "axon.db"

@contextmanager
def db():
    c = sqlite3.connect(DB)
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY, title TEXT);
    CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,
      chat INTEGER REFERENCES chats(id) ON DELETE CASCADE,
      role TEXT, text TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY, kind TEXT, text TEXT UNIQUE,
      source TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, goal TEXT, status TEXT, local INTEGER,
      steps TEXT, result TEXT);""")
    try:
        with c:
            yield c
    finally:
        c.close()

def new_chat(title):
    with db() as c:
        return c.execute("INSERT INTO chats(title) VALUES(?)", (title[:40],)).lastrowid

def chats():
    with db() as c:
        return [{"id": i, "title": t} for i, t in c.execute("SELECT * FROM chats ORDER BY id DESC")]

def add(chat, role, text):
    with db() as c:
        c.execute("INSERT INTO messages(chat,role,text) VALUES(?,?,?)", (chat, role, text))

def history(chat, limit=200):
    with db() as c:
        rows = c.execute("SELECT role,text FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?", (chat, limit))
        return [{"role": r, "text": t} for r, t in rows][::-1]

def delete(chat):
    with db() as c:
        c.execute("DELETE FROM chats WHERE id=?", (chat,))

def add_fact(text, kind="факт", source="вручную", replaces=None):
    with db() as c:
        if replaces:
            c.execute("DELETE FROM facts WHERE id=?", (replaces,))
        c.execute("INSERT OR IGNORE INTO facts(kind,text,source) VALUES(?,?,?)", (kind, text.strip()[:500], source))

def facts():
    with db() as c:
        rows = c.execute("SELECT id,kind,text,source,ts FROM facts ORDER BY id DESC")
        return [dict(zip(("id", "kind", "text", "source", "ts"), r)) for r in rows]

def edit_fact(fid, text):
    with db() as c:
        c.execute("UPDATE OR IGNORE facts SET text=?, source='вручную' WHERE id=?", (text.strip()[:500], fid))

def delete_fact(fid):
    with db() as c:
        c.execute("DELETE FROM facts WHERE id=?", (fid,))

def relevant(query, limit=20):
    """Preferences first, then facts sharing word stems with the query, then the newest."""
    stems = lambda t: {w[:5] for w in t.lower().split() if len(w) > 3}
    q = stems(query)
    ranked = sorted(facts(), key=lambda f: (f["kind"] == "предпочтение", len(q & stems(f["text"]))), reverse=True)
    return ranked[:limit]
