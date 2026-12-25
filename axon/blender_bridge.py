"""Runs inside Blender: executes the scripts A.X.O.N. drops into a folder."""
import sys, time, traceback
from pathlib import Path
import bpy

BOX = Path(sys.argv[sys.argv.index("--") + 1])

def scene():
    return "\n".join(f"{o.name} ({o.type}) pos={tuple(round(v, 2) for v in o.location)} "
                     f"size={tuple(round(v, 2) for v in o.dimensions)}" for o in list(bpy.context.scene.objects)[:60])

def run(code):
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.ed.undo_push(message="A.X.O.N.")
        exec(compile(code, "axon", "exec"), {"bpy": bpy})
        bpy.ops.ed.undo_push(message="A.X.O.N.")

def tick():
    try:
        (BOX / "alive").write_text(str(time.time()))
        command = BOX / "cmd.py"
        if command.exists():
            code = command.read_text(encoding="utf-8")
            command.unlink()
            try:
                run(code)
                result = "OK"
            except Exception:
                result = traceback.format_exc()[-600:]
            (BOX / "scene.txt").write_text(scene(), encoding="utf-8")
            (BOX / "result.txt").write_text(result, encoding="utf-8")
    except Exception:
        traceback.print_exc()
    return 0.5

bpy.app.timers.register(tick, first_interval=1.0, persistent=True)
