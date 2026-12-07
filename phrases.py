# Каталог своих фраз. Хранится в файле profiles/<игра>_phrases.json.
#
# Устройство: список элементов. Элемент — фраза или папка:
#   {"text": "Еду на A"}
#   {"folder": "Тактика", "items": [ {"text": "..."}, ... ]}
# Встроенных фраз нет: игрок создаёт их сам в редакторе фраз.

import json
import os


def load(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def save(path, items):
    with open(path, "w", encoding="utf-8") as file:
        json.dump(items, file, ensure_ascii=False, indent=2)


def all_texts(items):
    """Все тексты фраз из всех папок (для заранее сделанного перевода)."""
    texts = []
    for item in items:
        if "folder" in item:
            texts.extend(all_texts(item.get("items", [])))
        else:
            texts.append(item["text"])
    return texts
