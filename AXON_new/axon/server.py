import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from . import config, db, models

class Handler(BaseHTTPRequestHandler):
    def local_only(self):
        ok = self.headers.get("Host") in (f"{config.HOST}:{config.PORT}", f"localhost:{config.PORT}")
        if not ok:
            self.send_error(403)
        return ok

    def start(self, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.end_headers()

    def do_GET(self):
        if not self.local_only():
            return
        if self.path == "/":
            self.start("text/html")
            self.wfile.write((config.BASE / "web" / "index.html").read_bytes())
        elif self.path == "/history":
            self.start("application/json")
            self.wfile.write(json.dumps(db.history(100)).encode())
        else:
            self.send_error(404)

    def do_POST(self):
        if not self.local_only():
            return
        # Только JSON: чужие сайты не смогут молча слать запросы
        if self.path != "/chat" or self.headers.get("Content-Type") != "application/json":
            return self.send_error(400)
        try:
            size = int(self.headers.get("Content-Length", 0))
            text = json.loads(self.rfile.read(size))["text"].strip()
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.send_error(400)
        if not text:
            return self.send_error(400)
        db.save("user", text)
        self.start("text/plain")
        answer = ""
        try:
            system = [{"role": "system", "content": config.SYSTEM}]
            for part in models.stream(system + db.history()):
                answer += part
                self.wfile.write(part.encode())
                self.wfile.flush()
        except Exception as e:
            logging.exception("chat failed")
            try:
                self.wfile.write(f"\n[ошибка модели: {e}]".encode())
            except OSError:
                pass
        if answer:
            db.save("assistant", answer)

def run():
    logging.basicConfig(filename=config.LOG, level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(message)s")
    db.init()
    server = ThreadingHTTPServer((config.HOST, config.PORT), Handler)
    print(f"A.X.O.N.: http://{config.HOST}:{config.PORT}  (модель {config.MODEL})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
