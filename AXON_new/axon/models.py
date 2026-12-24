import json
import urllib.request
from . import config

def stream(messages):
    body = json.dumps({"model": config.MODEL, "messages": messages, "stream": True}).encode()
    req = urllib.request.Request(config.OLLAMA, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as res:
        for line in res:
            data = json.loads(line)
            if "error" in data:
                raise RuntimeError(data["error"])
            yield data.get("message", {}).get("content", "")
