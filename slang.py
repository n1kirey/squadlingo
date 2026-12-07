# Словарь игрового сленга и сокращений.
# Два слоя: общий словарь (profiles/common_slang.json, во всех играх) и словарь
# игры (profiles/<игра>_slang.json). Значение игры главнее общего. Формат обоих:
# {"gg": "хорошая игра", ...}.
# Игрок правит его сам в «Словаре сленга».
#
# Как используется:
#   - сообщение целиком из сокращения ("gg", "gl hf") -> значение из словаря,
#     переводчик не нужен;
#   - сокращение внутри фразы ("rtb pls") -> фраза переводится как обычно,
#     а под ней пояснение «rtb = вернуться на базу».

import json
import os
import re


def load(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def save(path, slang):
    with open(path, "w", encoding="utf-8") as file:
        json.dump(slang, file, ensure_ascii=False, indent=2)


def normalize(text):
    """'GG, WP!!' -> 'gg wp'. Знаки препинания убираются, регистр не важен."""
    return " ".join(re.findall(r"[\w']+", text.lower()))


def whole(slang, text):
    """Если всё сообщение — сокращение из словаря, возвращает его значение."""
    key = normalize(text)
    if not key:
        return None                    # «???», «!!!» — не сокращение
    for abbreviation, meaning in slang.items():
        if normalize(abbreviation) == key:
            return meaning
    return None


def explain(slang, text):
    """Пояснения для сокращений внутри фразы: ['rtb = вернуться на базу', ...]."""
    words = " " + normalize(text) + " "
    found = []
    for abbreviation, meaning in slang.items():
        key = normalize(abbreviation)
        if key and " " + key + " " in words:
            found.append(abbreviation + " = " + meaning)
    return found


# Значение-название (одно слово латиницей с заглавной: Discord, TeamSpeak) — это не пояснение,
# а замена: такое сокращение в переводе заменяется названием (см. protect.py, "names").
NAME = re.compile(r"^[A-Z][A-Za-z0-9]+$")


def names(slang):
    """Сокращения, которые в переводе заменяются названием: {"dc": "Discord", ...}."""
    return {key: meaning.strip() for key, meaning in slang.items()
            if normalize(key) and " " not in normalize(key) and NAME.match(str(meaning).strip())}


def merge(existing, incoming):
    """Импорт: добавляет из incoming только новые сокращения.
    Записи игрока (и их значения) не меняются. Возвращает (новый словарь, сколько добавлено)."""
    result = dict(existing)
    have = {normalize(key) for key in existing}
    added = 0
    for abbreviation, meaning in incoming.items():
        abbreviation, meaning = str(abbreviation).strip(), str(meaning).strip()
        if normalize(abbreviation) and meaning and normalize(abbreviation) not in have:
            result[abbreviation] = meaning
            have.add(normalize(abbreviation))
            added += 1
    return result, added


def combine(common, game):
    """Словарь для перевода: общий + словарь игры. Если сокращение есть в обоих,
    берётся значение игры (например, heat в War Thunder — снаряд)."""
    game_keys = {normalize(key) for key in game}
    result = {key: meaning for key, meaning in common.items() if normalize(key) not in game_keys}
    result.update(game)
    return result
