import asyncio, json, logging, re
from contextlib import asynccontextmanager
from . import memory, providers

def query(sql, *args):
    with memory.db() as c:
        cur = c.execute(sql, args)
        if cur.description:
            names = [d[0] for d in cur.description]
            return [dict(zip(names, r)) for r in cur]
        return cur.lastrowid

def add(goal, local_only):
    return query("INSERT INTO tasks(goal,status,local,steps,result) VALUES(?,'очередь',?,'[]','')", goal, int(local_only))

def tasks():
    return [{**t, "steps": json.loads(t["steps"])} for t in query("SELECT * FROM tasks ORDER BY id DESC")]

async def ask(prompt, local_only):
    text = ""
    async for ev in providers.reply([{"role": "user", "text": prompt}], local_only, memory.relevant(prompt)):
        if "error" in ev:
            raise RuntimeError(ev["error"])
        text += ev.get("t", "")
    return text

async def plan(goal, local_only):
    raw = await ask("Ты планировщик. Разбей задачу на 1–4 шага. Верни только JSON-массив "
                    '[{"role":"роль агента","task":"что сделать"}].\nЗадача: ' + goal, local_only)
    try:
        steps = json.loads(re.search(r"\[.*\]", raw, re.S)[0])[:4]
        return [{"role": str(s["role"]), "task": str(s["task"]), "out": ""} for s in steps] or 1 / 0
    except Exception:
        return [{"role": "Исполнитель", "task": goal, "out": ""}]

def save(tid, **fields):
    for name, value in fields.items():
        query(f"UPDATE tasks SET {name}=? WHERE id=?", value, tid)

def alive(tid):
    return bool(query("SELECT id FROM tasks WHERE id=?", tid))

async def run(task):
    """Every finished step is saved, so a restart or retry continues from it."""
    tid, goal, local = task["id"], task["goal"], bool(task["local"])
    try:
        save(tid, status="выполняется", result="")
        steps = task["steps"] or await plan(goal, local)
        save(tid, steps=json.dumps(steps, ensure_ascii=False))
        for step in steps:
            if not alive(tid):
                return
            if not step["out"]:
                done = "\n\n".join(s["out"] for s in steps if s["out"])
                step["out"] = await ask(f"Твоя роль: {step['role']}.\nОбщая цель: {goal}\nУже сделано:\n{done}\n\nТвой шаг: {step['task']}", local)
                save(tid, steps=json.dumps(steps, ensure_ascii=False))
        work = "\n\n".join(s["out"] for s in steps)
        final = await ask(f"Собери из материалов готовый ответ на задачу.\nЗадача: {goal}\nМатериалы:\n{work}", local) if len(steps) > 1 else work
        check = await ask(f"Ты проверяющий. Если ответ решает задачу без ошибок, напиши только OK. Иначе перечисли проблемы.\nЗадача: {goal}\nОтвет:\n{final}", local)
        if not check.strip().upper().startswith(("OK", "ОК")):
            final = await ask(f"Исправь ответ по замечаниям.\nЗадача: {goal}\nОтвет:\n{final}\nЗамечания:\n{check}", local)
        save(tid, status="готово", result=final)
    except Exception as e:
        logging.getLogger("axon").warning("task %s: %s", tid, type(e).__name__)
        save(tid, status="ошибка", result=str(e)[:500])

async def worker():
    reset = "UPDATE tasks SET status='очередь' WHERE status='выполняется'"
    query(reset)
    while True:
        queued = [t for t in tasks() if t["status"] == "очередь"]
        if queued:
            await run(queued[-1])
        else:
            await asyncio.sleep(1)

@asynccontextmanager
async def lifespan(app):
    job = asyncio.create_task(worker())
    yield
    job.cancel()
