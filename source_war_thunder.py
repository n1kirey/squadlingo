# Модуль «Источник чата» для War Thunder.
#
# Во время игры War Thunder сам открывает на компьютере локальную страницу
# http://127.0.0.1:8111 (её же использует браузерная карта игры).
# Запрос /gamechat?lastId=N возвращает сообщения чата с номером больше N.
#
# Мы только ЧИТАЕМ этот адрес. В игру ничего не отправляем,
# в её процесс и файлы не лезем.
#
# Ожидаемый формат ответа (по примерам с форума игры) — список вида:
#   [{"id": 5, "msg": "текст", "sender": "Ник", "enemy": false,
#     "mode": "Team", "time": 123}, ...]
# Формат нужно подтвердить на настоящей игре. Для этого включено сохранение
# «сырых» ответов в файл logs/gamechat_raw.log (настройка save_raw в профиле).

import json
import os
import re
import time
import urllib.request

import logs
import paths
from ui import t

LOG_DIR = paths.LOGS   # %APPDATA%\<APP_NAME>\logs

# Названия каналов чата по-русски.
# Режим чата игра пишет на языке своего интерфейса: английском, русском, украинском…
# Всё приводим к одному виду (ключ mode.* в файлах языков интерфейса).
# Незнакомое значение показываем как есть.
MODES = {
    "team": "team", "команда": "team", "команде": "team", "команді": "team",
    "all": "all", "все": "all", "всем": "all", "всі": "all", "всім": "all",
    "squad": "squad", "отряд": "squad", "отряду": "squad", "загін": "squad", "загону": "squad",
    "private": "private", "лично": "private", "личное": "private", "особисто": "private",
    "приватно": "private",
}


def mode_name(mode):
    """Режим чата на языке интерфейса: 'Команда' -> 'команде' / 'team'."""
    code = MODES.get(mode.strip().lower())
    return t("mode." + code) if code else mode


class WarThunderSource:
    def __init__(self, settings):
        self.url = settings.get("url", "http://127.0.0.1:8111").rstrip("/")
        self.save_raw = settings.get("save_raw", False)
        self.last_id = 0
        self.connected = False
        self.first_batch = True

    def read_new(self):
        """Возвращает список новых сообщений: [{"nick", "text", "enemy", "mode"}].

        Если игра не запущена или не в бою, возвращает пустой список
        и выставляет self.connected = False.
        """
        address = f"{self.url}/gamechat?lastId={self.last_id}"
        try:
            with urllib.request.urlopen(address, timeout=2) as answer:
                raw = answer.read().decode("utf-8", errors="replace")
        except Exception:
            if self.connected:
                # Связь пропала (игра закрыта). При следующем подключении
                # нумерация может начаться заново, поэтому сбрасываем счётчик.
                self.last_id = 0
                self.first_batch = True
            self.connected = False
            return []

        self.connected = True

        try:
            data = json.loads(raw)
        except ValueError:
            self._save_raw("НЕ JSON: " + raw[:500])
            return []

        if not isinstance(data, list):
            self._save_raw("НЕ СПИСОК: " + raw[:500])
            return []

        if data:
            self._save_raw(raw)

        messages = []
        for item in data:
            if not isinstance(item, dict):
                continue
            number = item.get("id", 0)
            if isinstance(number, int) and number > self.last_id:
                self.last_id = number
            text = clean(item.get("msg") or item.get("message") or item.get("text") or "")
            nick = clean(item.get("sender") or item.get("from") or "")
            if not text:
                continue
            mode = str(item.get("mode", "")).strip().lower()
            messages.append({
                "nick": nick or "?",
                "text": text,
                "enemy": bool(item.get("enemy", False)),
                "mode": mode_name(mode),
            })

        # При первом подключении игра может отдать всю историю боя.
        # Показываем только последние 10, чтобы не завалить окно.
        if self.first_batch:
            self.first_batch = False
            messages = messages[-10:]

        return messages

    def _save_raw(self, text):
        """Дописывает ответ игры в файл, чтобы потом проверить формат."""
        if not self.save_raw:
            return
        # Журнал с ограничением размера: 2 МБ и 3 старые копии (logs.py).
        logs.append(os.path.join(LOG_DIR, "gamechat_raw.log"),
                    time.strftime("%Y-%m-%d %H:%M:%S") + "  " + text + "\n")


def clean(text):
    """Убирает разметку цвета вроде <color=#FF0000>...</color> и лишние пробелы."""
    text = re.sub(r"<[^>]{1,40}>", "", str(text))
    return text.strip()
