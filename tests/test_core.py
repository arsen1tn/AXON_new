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

def test_task_pipeline_and_resume(tmp_path, monkeypatch):
    import asyncio
    from axon import agents
    monkeypatch.setattr(memory, "DB", tmp_path / "a.db")
    fail = [True]
    async def ask(prompt, local):
        if "планировщик" in prompt:
            return '[{"role":"A","task":"раз"},{"role":"B","task":"два"}]'
        if "Твоя роль: B" in prompt and fail.pop() if fail else False:
            raise RuntimeError("лимит")
        return "OK" if "проверяющий" in prompt else "готовый текст"
    monkeypatch.setattr(agents, "ask", ask)
    agents.add("цель", False)
    asyncio.run(agents.run(agents.tasks()[0]))
    t = agents.tasks()[0]
    assert t["status"] == "ошибка" and t["steps"][0]["out"]
    asyncio.run(agents.run(t))
    assert agents.tasks()[0]["status"] == "готово"

def test_tools_permissions(tmp_path, monkeypatch):
    from axon import tools
    monkeypatch.setattr(tools, "FOLDERS", tmp_path / "f.json")
    work = tmp_path / "work"
    work.mkdir()
    (work / "a.txt").write_text("hello")
    (work / ".env").write_text("secret")
    (tmp_path / "out.txt").write_text("x")
    tools.set_folders([str(work)])
    assert tools.handle("прочитай", str(work / "a.txt"), False)["t"] == "hello"
    for bad in (work / ".env", work / ".." / "out.txt"):
        assert tools.allowed(str(bad)) is None
    opened = []
    monkeypatch.setattr(tools, "launch", opened.append)
    tools.handle("открой", str(work / "a.txt"), False)
    monkeypatch.setattr(tools, "start_apps", lambda: [{"Name": "Google Chrome", "AppID": "Chrome"}])
    tools.handle(*tools.parse("запусти хром"), False)
    assert opened == [str(work / "a.txt"), "shell:AppsFolder\\Chrome"]

def test_voice_commands():
    from axon import voice
    assert voice.normalize("Аксон, открой калькулятор.") == "открой: калькулятор"
    assert voice.normalize("эй аксон как дела?") == "как дела?"
    from axon import tools
    assert tools.parse("Аксин, открой калкуляторов") == ("открой", "калкуляторов")
    assert tools.parse("напиши стих про кота") is None
    sent = []
    tools.keyboard.send = lambda *a: sent.append(a) or "Калькулятор"
    tools.handle(*tools.parse("напиши там 123 000 минус 1569121"), False)
    assert sent == [("123000-1569121", True)]

def test_skills(tmp_path, monkeypatch):
    import asyncio
    from axon import skills, tools
    monkeypatch.setattr(skills, "OUT", tmp_path)
    monkeypatch.setattr(skills, "blender_exe", lambda: "blender")
    async def ask(*a):
        return "FILE: ../x.py\n```python\nprint(1)\n```"
    monkeypatch.setattr(skills.agents, "ask", ask)
    run = lambda text: asyncio.run(skills.handle(*skills.parse(text), False))
    run("код: тест")
    run("код: тест")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["x.py", "x_2.py"]
    from axon import blender
    sent = []
    monkeypatch.setattr(blender, "send", lambda code, exe: sent.append(code) or "Готово")
    assert run("blender: куб")["t"] == "Готово" and sent
    assert blender.harmless("import bpy\nbpy.ops.mesh.primitive_cube_add()")
    for bad in ("import os", "open('x')", "bpy.ops.wm.quit_blender()"):
        assert not blender.harmless(bad)
    assert "Сейчас" in run("время")['t']

def test_blender_phrases():
    from axon import skills
    assert skills.parse("Аксон, открой блендер.") == ("blender", "")
    assert skills.parse("в блендере добавь куб") == ("blender", "добавь куб")
    assert skills.parse("блендер: стол") == ("blender", "стол")
    assert skills.parse("открой калькулятор") is None

def test_chatty_speech(tmp_path, monkeypatch):
    from axon import router, tools
    monkeypatch.setattr(memory, "DB", tmp_path / "r.db")
    said = "значит открой калькулятор. Напиши там"
    assert router.needed(said) and not router.needed("открой калькулятор") and not router.needed("как дела")
    async def ask(*a):
        return '["открой калькулятор"]'
    opened = []
    monkeypatch.setattr(router.agents, "ask", ask)
    monkeypatch.setattr(tools, "launch", opened.append)
    c = TestClient(server.app, base_url="http://127.0.0.1")
    r = c.post("/api/chat", json={"text": said}, headers={"X-Axon": "1"})
    assert opened == ["calc.exe"] and "Открываю" in r.text

def test_dictated_numbers():
    from axon import numbers
    assert numbers.expression("1,3 млн. 161 минус 121,100") == "1300161-121100"
    assert numbers.expression("123 000 минус 1569121") == "123000-1569121"
    assert numbers.expression("2,5 умножить на 4") == "2,5*4"
    assert numbers.expression("стих про кота") is None
    assert numbers.expression("1.321161-1211") == "1321161-1211"
    assert numbers.expression("1.321.161 минус 1,211") == "1321161-1211"
    assert numbers.expression("0,125 плюс 2,5") == "0,125+2,5"

def test_listens_without_wake_word(monkeypatch):
    import sys, types
    from axon import voice
    class Mic:
        read_available = 0
        def __init__(self, **k): self.n = 0
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self, n):
            self.n += 1
            if self.n > 3:
                voice.stop.set() if voice.state["texts"] else None
            return b"\0\0" * n, False
    class Ear:
        def __init__(self, *a): pass
        def AcceptWaveform(self, b): return True
        def Result(self): return '{"text": "открой калькулятор"}'
    class Whisper:
        def __init__(self, *a, **k): pass
        def transcribe(self, *a, **k):
            return [types.SimpleNamespace(text="Открой калькулятор.")], None
    fake = lambda **k: types.SimpleNamespace(**k)
    monkeypatch.setitem(sys.modules, "sounddevice", fake(RawInputStream=Mic))
    monkeypatch.setitem(sys.modules, "vosk", fake(Model=lambda **k: None, KaldiRecognizer=Ear, SetLogLevel=int))
    monkeypatch.setitem(sys.modules, "faster_whisper", fake(WhisperModel=Whisper))
    monkeypatch.setenv("VOICE_PAUSE", "0.01")
    voice.stop.clear()
    voice.state.update(texts=[], mute=0)
    voice.loop()
    assert voice.state["texts"][0].lower() == "открой: калькулятор"

def test_screen_without_confirmation(monkeypatch):
    from axon import tools
    async def act(kind, arg):
        return "вижу"
    monkeypatch.setattr(tools, "act", act)
    monkeypatch.setenv("GEMINI_API_KEY", "x" * 20)
    assert tools.handle("экран", "что там", False) == {"t": "вижу"}

def test_screen_phrases():
    from axon import tools
    assert tools.parse("Так, ну скажи что у меня сейчас на экране")[0] == "экран"
    assert tools.parse("посмотри на экран")[0] == "экран"
    assert tools.parse("я купил новый монитор") is None

def test_scene_request_without_the_word_blender():
    from axon import router
    said = "Сделай новый проект General и там удали все со сцены и поставь столб, как из древней Греции"
    assert router.needed(said)
    assert not router.needed("сделай мне комплимент")

def test_broken_scene_script_is_repaired(monkeypatch):
    import asyncio
    from axon import skills
    answers = ["```python\nx = 1 oops here\n```", "```python\nimport bpy\n```", "```python\nimport bpy\n```"]
    results = ["Blender выдал ошибку:\nKeyError", "Готово"]
    async def ask(*a):
        return answers.pop(0)
    monkeypatch.setattr(skills.agents, "ask", ask)
    monkeypatch.setattr(skills, "blender_exe", lambda: "blender")
    monkeypatch.setattr(skills.blender, "send", lambda *a: results.pop(0))
    assert asyncio.run(skills.handle("blender", "куб", False)) == {"t": "Готово"}
    assert not answers and not results
