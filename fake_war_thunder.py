# Имитатор War Thunder для проверки БЕЗ игры.
#
# Поднимает на этом компьютере тот же адрес, что и игра (127.0.0.1:8111),
# и каждые 2–4 секунды «пишет» в чат выдуманное сообщение на разных языках.
# Адрес доступен только с этого компьютера.
#
# В программе: «Инструменты → Проверка без игры» (включить и выключить).
# Отдельно (игра при этом должна быть ЗАКРЫТА, иначе адрес занят):
#   python fake_war_thunder.py
# Остановить: Ctrl+C в окне терминала.

import json
import random
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PORT = 8111

# Выдуманные игроки и фразы. Формат как у игры (по примерам с форума).
SAMPLES = [
    ("Ivan_PL", False, "Team", "Cześć, jedziemy na A"),
    ("Ivan_PL", False, "Team", "uwaga, czołg za domem"),
    ("xiaolong88", True, "All", "你好，我们去B点"),
    ("xiaolong88", True, "All", "小心右边有坦克"),
    ("Sakura_JP", False, "Team", "右側に敵がいます"),
    ("Sakura_JP", False, "Team", "ありがとう！"),
    ("KimTank", True, "All", "좋은 게임이었어요"),
    ("John_Smith", False, "Team", "cap C please, we are losing"),
    ("John_Smith", False, "Team", "ok"),
    ("Hans_DE", False, "Squad", "Panzer links hinter dem Haus"),
    ("Hans_DE", False, "Squad", "ja"),
    ("Mehmet", True, "All", "iyi oyun arkadaşlar"),
    ("Pedro", False, "Team", "vamos todos a B"),
    ("Petro_UA", False, "Team", "Їдемо на точку А, прикрийте"),
    ("Vasya", False, "Team", "кто на A? помогите"),
    ("noob123", False, "All", "gg"),
    ("noob123", False, "All", "asdkj"),
]

messages = []
lock = threading.Lock()


def add_messages_forever(stop_event):
    number = 0
    while not stop_event.wait(random.uniform(2, 4)):
        nick, enemy, mode, text = random.choice(SAMPLES)
        number += 1
        with lock:
            messages.append({"id": number, "msg": text, "sender": nick,
                             "enemy": enemy, "mode": mode, "time": int(time.time())})
        # Тексты сообщений не печатаем: вывод программы попадает в журнал, а оттуда — в отчёт об ошибке.


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        address = urlparse(self.path)
        if address.path != "/gamechat":
            self.send_error(404)
            return
        last_id = int(parse_qs(address.query).get("lastId", ["0"])[0])
        with lock:
            new = [m for m in messages if m["id"] > last_id]
        body = json.dumps(new, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # не засорять терминал запросами


class FakeServer:
    """Имитатор, который программа включает и выключает из меню «Инструменты»."""

    def __init__(self):
        self.server = None
        self.stop_event = None

    @property
    def running(self):
        return self.server is not None

    def start(self):
        """Ошибка OSError, если адрес занят (например, открыта игра)."""
        with lock:
            messages.clear()
        self.server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        self.stop_event = threading.Event()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        threading.Thread(target=add_messages_forever, args=(self.stop_event,), daemon=True).start()
        print(f"Имитатор War Thunder запущен: 127.0.0.1:{PORT}")

    def stop(self):
        if self.server:
            self.stop_event.set()
            self.server.shutdown()
            self.server.server_close()
            self.server = None
            print("Имитатор War Thunder остановлен.")


if __name__ == "__main__":
    # Чтобы иероглифы не роняли имитатор, если вывод перенаправлен в файл.
    sys.stdout.reconfigure(errors="replace")
    threading.Thread(target=add_messages_forever, args=(threading.Event(),), daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Имитатор War Thunder запущен: http://127.0.0.1:{PORT}/gamechat?lastId=0")
    print("Остановить: Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Остановлено.")
