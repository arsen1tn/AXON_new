import os
from pathlib import Path
from dotenv import load_dotenv, set_key

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
load_dotenv(ENV, encoding="utf-8-sig")

def get(name, default=""):
    return os.getenv(name) or default

def save_key(key):
    set_key(str(ENV), "GEMINI_API_KEY", key)
    os.environ["GEMINI_API_KEY"] = key
