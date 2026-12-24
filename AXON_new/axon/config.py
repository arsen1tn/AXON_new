import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
HOST = "127.0.0.1"
PORT = int(os.getenv("AXON_PORT", "8765"))
MODEL = os.getenv("AXON_MODEL", "qwen2.5:3b")
OLLAMA = os.getenv("AXON_OLLAMA", "http://127.0.0.1:11434/api/chat")
DB = BASE / "axon.db"
LOG = BASE / "axon.log"
SYSTEM = ("Ты A.X.O.N., личный ассистент. Спокойный, уверенный, честный, "
          "с лёгким сарказмом. Отвечай на языке пользователя. "
          "Не утверждай, что сделал то, чего не делал.")
