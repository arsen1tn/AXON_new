import json, logging, re
from logging.handlers import RotatingFileHandler
from starlette.background import BackgroundTask
from fastapi.concurrency import run_in_threadpool
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
from . import agents, config, memory, providers, router, skills, tools, voice

logging.getLogger("axon").addHandler(RotatingFileHandler(
    config.DATA / "axon.log", maxBytes=500_000, backupCount=2, encoding="utf-8"))
app = FastAPI(lifespan=agents.lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

@app.middleware("http")
async def own_page_only(request: Request, call_next):
    if request.method != "GET" and request.headers.get("x-axon") != "1":
        return JSONResponse({"detail": "forbidden"}, 403)
    return await call_next(request)

class Message(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    chat: int | None = None
    local_only: bool = False
    learn: bool = True

class Fact(BaseModel):
    text: str = Field(min_length=1, max_length=500)

class Key(BaseModel):
    key: str = Field(min_length=10, max_length=200)

@app.get("/")
def page():
    return FileResponse(config.ROOT / "axon/web/index.html")

@app.get("/api/state")
def state():
    return {"has_key": bool(config.get("GEMINI_API_KEY")), "chats": memory.chats()}

@app.get("/api/chats/{chat}")
def messages(chat: int):
    return memory.history(chat)

@app.delete("/api/chats/{chat}")
def remove(chat: int):
    memory.delete(chat)
    return {}

@app.get("/api/facts")
def list_facts():
    return memory.facts()

@app.post("/api/facts/{fid}")
def change_fact(fid: int, body: Fact):
    memory.edit_fact(fid, body.text)
    return {}

@app.delete("/api/facts/{fid}")
def forget(fid: int):
    memory.delete_fact(fid)
    return {}

async def learn(text):
    try:
        known = memory.facts()[:100]
        ids = {f["id"] for f in known}
        for f in await providers.extract(text, known):
            old = f.get("replaces")
            memory.add_fact(f["text"], f.get("kind", "факт"), "авто", old if old in ids else None)
    except Exception as e:
        logging.getLogger("axon").warning("memory: %s", type(e).__name__)

@app.get("/api/tasks")
def list_tasks():
    return agents.tasks()

@app.post("/api/tasks/{tid}/retry")
def retry(tid: int):
    agents.query("UPDATE tasks SET status='очередь' WHERE id=? AND status='ошибка'", tid)
    return {}

@app.delete("/api/tasks/{tid}")
def drop(tid: int):
    agents.query("DELETE FROM tasks WHERE id=?", tid)
    return {}

class Folders(BaseModel):
    items: list[str] = Field(max_length=20)

@app.get("/api/folders")
def get_folders():
    return tools.folders()

@app.post("/api/folders")
def put_folders(body: Folders):
    tools.set_folders(body.items)
    return {}

@app.post("/api/confirm/{key}")
async def confirm(key: str):
    return {"text": await tools.confirm(key)}

class Switch(BaseModel):
    on: bool

@app.get("/api/voice")
def voice_state(speaking: bool = False):
    return voice.poll(speaking)

@app.post("/api/voice")
def voice_switch(body: Switch):
    voice.switch(body.on)
    return {}

@app.post("/api/key")
async def set_key(body: Key):
    key = body.key.strip()
    try:
        c = providers.client(key)
        await c.aio.models.list()
    except Exception as e:
        raise HTTPException(400, providers.explain(e))
    config.save_key(key)
    return {}

@app.post("/api/chat")
async def chat(body: Message):
    cid = body.chat or memory.new_chat(body.text)
    memory.add(cid, "user", body.text)
    hist = memory.history(cid, 30)

    cmd = re.match(r"\s*(?:запомни|remember)\b[\s,:]*(?:что |that )?(.+)", body.text, re.I | re.S)

    job = re.match(r"\s*задача\s*:\s*(.+)", body.text, re.I | re.S)

    skill = skills.parse(body.text)
    tool = None if skill else tools.parse(body.text)

    async def stream():
        answer = ""
        yield json.dumps({"chat": cid}) + "\n"
        try:
            if not job and router.needed(body.text):
                commands = await router.extract(body.text, body.local_only)
                if commands:
                    answer = "(выполнены команды, вывод не сохраняется)"
                    async for ev in router.execute(commands, body.local_only):
                        yield json.dumps(ev, ensure_ascii=False) + "\n"
                    return
            if skill:
                try:
                    ev = await skills.handle(*skill, body.local_only)
                except Exception as e:
                    logging.getLogger("axon").warning("skill %s: %s", skill[0], type(e).__name__)
                    ev = {"t": f"Не получилось: {type(e).__name__}: {e}"[:300]}
                answer = ev["t"]
                yield json.dumps(ev, ensure_ascii=False) + "\n"
                return
            if tool:
                ev = await run_in_threadpool(tools.handle, *tool, body.local_only)
                # output stays out of history, so file contents never reach the cloud later
                answer = f"(выполнена команда «{tool[0]}», вывод не сохраняется)"
                yield json.dumps(ev, ensure_ascii=False) + "\n"
                return
            if job:
                tid = agents.add(job[1].strip(), body.local_only)
                answer = f"Задача №{tid} поставлена в очередь. Ход выполнения — в «Задачах»."
                yield json.dumps({"t": answer}, ensure_ascii=False) + "\n"
                return
            if cmd:
                memory.add_fact(cmd[1])
                answer = "Запомнил: " + cmd[1].strip()[:500]
                yield json.dumps({"t": answer}, ensure_ascii=False) + "\n"
                return
            async for ev in providers.reply(hist, body.local_only, memory.relevant(body.text)):
                answer += ev.get("t", "")
                yield json.dumps(ev, ensure_ascii=False) + "\n"
        finally:
            if answer:
                memory.add(cid, "assistant", answer)

    auto = body.learn and not body.local_only and not cmd and not job and not tool and not skill and len(body.text) > 15
    return StreamingResponse(stream(), media_type="application/x-ndjson",
                             background=BackgroundTask(learn, body.text) if auto else None)
