import socket, threading, time, webbrowser
import uvicorn
from axon.server import app

URL = "http://127.0.0.1:8765"
server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8765, log_level="warning"))

with socket.socket() as s:
    if s.connect_ex(("127.0.0.1", 8765)) == 0:
        raise SystemExit("Порт 8765 занят: закройте старый A.X.O.N. и запустите снова.")
thread = threading.Thread(target=server.run, daemon=True)
thread.start()
while not server.started and thread.is_alive():
    time.sleep(0.1)
try:
    import webview
    webview.create_window("A.X.O.N.", URL, width=1100, height=750, background_color="#1b1b20")
    webview.start()
except Exception as e:
    print("Окно недоступно, открываю браузер:", e)
    webbrowser.open(URL)
    thread.join()
