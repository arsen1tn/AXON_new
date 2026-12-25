import ast, os, subprocess, time
from . import config

BOX = config.DATA / "blender"
MODULES = {"bpy", "bmesh", "math", "random", "mathutils"}
RISKY = {"open", "exec", "eval", "compile", "getattr", "__import__", "globals", "wm", "app", "utils", "libraries",
         "save", "save_render", "filepath", "script", "text", "texts", "preferences", "driver_add", "export_scene"}

def harmless(code):
    """A filter against obvious file or system access. It is not a sandbox."""
    try:
        nodes = list(ast.walk(ast.parse(code)))
    except SyntaxError:
        return False
    for n in nodes:
        if isinstance(n, ast.Import) and any(a.name not in MODULES for a in n.names):
            return False
        if isinstance(n, ast.ImportFrom) and n.module not in MODULES:
            return False
        name = getattr(n, "attr", None) or getattr(n, "id", None) or getattr(n, "name", None)
        if isinstance(name, str) and (name in RISKY or name.startswith(("__", "export", "import_"))):
            return False
    return True

def alive():
    try:
        return time.time() - (BOX / "alive").stat().st_mtime < 3
    except OSError:
        return False

def scene():
    path = BOX / "scene.txt"
    return path.read_text(encoding="utf-8") if alive() and path.exists() else ""

def send(code, exe, timeout=45):
    """Runs code in the open Blender window, starting one first if needed."""
    BOX.mkdir(parents=True, exist_ok=True)
    result = BOX / "result.txt"
    result.unlink(missing_ok=True)
    running = alive()
    (BOX / "cmd.tmp").write_text(code, encoding="utf-8")
    os.replace(BOX / "cmd.tmp", BOX / "cmd.py")
    if not running:
        subprocess.Popen([exe, "--python", str(config.ROOT / "axon/blender_bridge.py"), "--", str(BOX)])
    end = time.time() + timeout
    while time.time() < end:
        if result.exists():
            time.sleep(0.1)
            text = result.read_text(encoding="utf-8")
            return "Готово, смотри в Blender. Отменить: Ctrl+Z." if text == "OK" else f"Blender выдал ошибку:\n{text}"
        time.sleep(0.3)
    (BOX / "cmd.py").unlink(missing_ok=True)
    return "Blender не ответил. Подождите, пока он откроется, и повторите команду."
