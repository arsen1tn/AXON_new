from fastapi.testclient import TestClient
from axon import memory, providers, server

def test_chat_persists_and_falls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "DB", tmp_path / "t.db")
    async def bad(model, h, s):
        raise RuntimeError
        yield
    async def good(model, h, s):
        yield "привет"
    monkeypatch.setattr(providers, "route", lambda *a: [(bad, "a"), (good, "b")])
    c = TestClient(server.app, base_url="http://127.0.0.1")
    assert c.post("/api/chat", json={"text": "hi"}).status_code == 403
    r = c.post("/api/chat", json={"text": "hi"}, headers={"X-Axon": "1"})
    assert "привет" in r.text and '"b"' in r.text
    cid = memory.chats()[0]["id"]
    assert [m["role"] for m in memory.history(cid)] == ["user", "assistant"]
    memory.delete(cid)
    assert memory.history(cid) == []

def test_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "DB", tmp_path / "m.db")
    c = TestClient(server.app, base_url="http://127.0.0.1")
    c.post("/api/chat", json={"text": "запомни, что я пишу на Python"}, headers={"X-Axon": "1"})
    old = memory.facts()[0]
    assert old["text"] == "я пишу на Python"
    async def fake(text, known):
        return [{"kind": "факт", "text": "пишет на Java", "replaces": old["id"]}]
    monkeypatch.setattr(providers, "extract", fake)
    async def answer(*a):
        yield {"t": "ок"}
    monkeypatch.setattr(providers, "reply", answer)
    c.post("/api/chat", json={"text": "теперь я пишу только на Java"}, headers={"X-Axon": "1"})
    assert [f["text"] for f in memory.facts()] == ["пишет на Java"]
