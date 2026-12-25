"""Finds the commands inside chatty speech."""
import asyncio, json, random, re
from . import agents, blender, memory, skills, tools

TRIGGER = re.compile(r"откр|запус|напиш|напечат|введи|бл[еэ]нд|blender|найди|поищи|поиск|загугли|процесс|запомни|экран", re.I)
SCENE = re.compile(r"сцен|проект general|\b3[dд]\b|куб|сфер|шар\b|цилиндр|столб|колонн|модел|объект|камер|ламп", re.I)
EDIT = re.compile(r"сделай|поставь|добавь|удали|убери|создай|покрась|увеличь|уменьши|передвинь|поверни|смоделируй", re.I)
QUIPS = ["Ладно, уговорил.", "Хорошо, сделаю вид, что сам ты не мог.", "Эх. Ну смотри, как надо."]
PROMPT = """Пользователь говорит многословно, с паразитами и отвлечениями. Выдели только то, что он просит сделать прямо сейчас.
Верни JSON-массив строк по порядку, только в этих форматах:
"открой X" (программа, сайт, папка), "напиши там X" (напечатать в открытом окне; пример вычисляй не сам, а передай как есть),
"blender: X", "поиск: X" (в интернете), "найди: X" (файл на компьютере), "процессы", "запомни X", "экран: X".
Если он только рассуждает, спрашивает или команда не закончена, не добавляй её. Нет команд — верни [].
Просьба о 3D-сцене (создать, удалить, изменить объекты, новый проект в Blender) — это ОДНА команда "blender: ..." со всем описанием, даже без слова «блендер».
Фраза: """

def direct(text):
    return skills.parse(text) or tools.parse(text)

def needed(text):
    text = tools.strip_name(text).strip()
    scene = EDIT.search(text) and (SCENE.search(text) or blender.alive())
    if re.match(r"(задача|код)\s*:", text, re.I) or not (scene or TRIGGER.search(text)):
        return False
    several = re.search(r"[.!?]\s+\S|\s(и|потом|затем)\s", text)
    plain = direct(text) or re.match(r"запомни\b", text, re.I)
    return not (plain and len(text) < 60 and not several)

async def extract(text, local_only):
    try:
        raw = await agents.ask(f"Blender сейчас открыт: {'да' if blender.alive() else 'нет'}.\n{PROMPT}{text}", local_only)
        found = json.loads(re.search(r"\[.*\]", raw, re.S)[0])
        return [c for c in found if isinstance(c, str)][:5]
    except Exception:
        return []

async def execute(commands, local_only):
    if any(c.startswith("blender") for c in commands):
        yield {"t": random.choice(QUIPS) + "\n"}
    for command in commands:
        note = re.match(r"запомни\b[\s,:]*(.+)", command, re.I | re.S)
        try:
            if note:
                memory.add_fact(note[1])
                yield {"t": "Запомнил.\n"}
                continue
            if skill := skills.parse(command):
                event = await skills.handle(*skill, local_only)
            elif tool := tools.parse(command):
                event = await asyncio.to_thread(tools.handle, *tool, local_only)
            else:
                continue
        except Exception as e:
            event = {"t": f"Не получилось «{command}»: {type(e).__name__}"}
        yield {**event, "t": event["t"] + "\n"}
        if "confirm" in event:
            return  # wait for the user before anything else
        if command.startswith("открой"):
            await asyncio.sleep(2.5)  # let the window appear before typing into it
