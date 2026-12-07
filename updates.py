# Проверка обновлений: один запрос к GitHub Releases при запуске программы.
#
# - Только узнаём номер последней версии и адрес её страницы. Ничего не скачиваем
#   и не устанавливаем: если есть новее, в окне появляется строка со ссылкой.
# - Запрос идёт в фоне с коротким ожиданием; нет интернета — молча ничего.
# - Отключается в «Настройки → Проверять обновления» ("check_updates": false в settings.json).

import json
import re
import urllib.request

import paths

TIMEOUT = 5


def latest_url():
    return f"https://api.github.com/repos/{paths.REPO}/releases/latest"


def version_key(text):
    """Номер версии -> то, что можно сравнивать.
    a0.1 < b0.9 < b0.10 < rc1 < v1.0 < v1.0.1. Непонятный номер -> None."""
    text = str(text or "").strip().lower()
    found = re.match(r"^(?:v(?=\d)|(alpha|a|beta|b|rc))?\s*(\d+(?:\.\d+)*)$", text)
    if not found:
        return None
    stage = {"alpha": 0, "a": 0, "beta": 1, "b": 1, "rc": 2}.get(found.group(1), 3)
    numbers = [int(part) for part in found.group(2).split(".")]
    while len(numbers) > 1 and numbers[-1] == 0:
        numbers.pop()                  # 1.0 == 1
    if stage < 3:
        # Бета 0.9 и rc1 — это ещё до версии 1.0.
        return (0, stage, numbers)
    return (1, stage, numbers)


def is_newer(remote, current):
    new, old = version_key(remote), version_key(current)
    return new is not None and old is not None and new > old


def check(current=None, url=None, timeout=TIMEOUT):
    """Есть ли версия новее. Возвращает {"version", "url"} или None (нет новее, нет сети,
    нет релизов, непонятный ответ). Никогда не бросает исключение."""
    current = current or paths.VERSION
    request = urllib.request.Request(url or latest_url(), headers={
        "User-Agent": paths.APP_NAME, "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            data = json.loads(answer.read(200_000).decode("utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("draft"):
        return None
    tag = str(data.get("tag_name") or "")
    page = str(data.get("html_url") or "")
    if not page.startswith("https://github.com/"):
        page = f"https://github.com/{paths.REPO}/releases"
    if is_newer(tag, current):
        return {"version": tag, "url": page}
    return None


def enabled(settings):
    return settings.get("check_updates", True)
