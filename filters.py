# Подсветка обращений и чёрный список.
#
# Подсветка (раздел "mention" профиля, по умолчанию выключена):
#   строка подсвечивается, если в чужом сообщении есть ваш ник (my_nick)
#   или слово из вашего списка (сокращение ника, ник кириллицей…).
#   Совпадение без учёта регистра и только целым словом: «Bob» не находится
#   в «Bobcat». Для экрана (OCR) прощаем частые ошибки распознавания:
#   1 / l / I / i и 0 / O. Свои сообщения не подсвечиваются. Без звука.
#
# Чёрный список (раздел "blacklist" профиля): записи
#   {"kind": "nick" | "phrase", "value": "...", "action": "raw" | "hide"}
#   raw  — «не переводить»: сообщение показывается как есть, без перевода;
#   hide — «скрывать»: сообщение не показывается, в окне видно «скрыто сообщений: N».
#   Ник сравнивается целиком без учёта регистра, фраза ищется внутри текста.

import re
from ui import t

# Буквы, которые распознавание экрана часто путает: приводим к одной.
OCR_SAME = str.maketrans({"1": "l", "|": "l", "i": "l", "0": "o"})

def action_name(action):
    """Действие записи чёрного списка на языке интерфейса."""
    return t("blacklist.action_raw" if action == "raw" else "blacklist.action_hide")


def kind_name(kind):
    """Вид записи чёрного списка на языке интерфейса."""
    return t("blacklist.kind_nick" if kind == "nick" else "blacklist.kind_phrase")


def normalize(text, ocr=False):
    text = text.lower()
    return text.translate(OCR_SAME) if ocr else text


def mention_words(profile):
    """Слова для подсветки: ник из профиля и свои варианты игрока."""
    words = [profile.get("my_nick", "")] + list(profile.get("mention", {}).get("words", []))
    return [w.strip() for w in words if isinstance(w, str) and w.strip()]


def contains_word(text, word, ocr=False):
    """Есть ли word в text целым словом (без учёта регистра)."""
    text, word = normalize(text, ocr), normalize(word, ocr)
    return re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text) is not None


def is_mention(message, profile, ocr=False):
    """Подсветить ли сообщение: подсветка включена, сообщение чужое, есть слово из списка."""
    if not profile.get("mention", {}).get("enabled") or message.get("own"):
        return False
    my_nick = profile.get("my_nick", "").strip()
    if my_nick and normalize(message.get("nick", "")) == normalize(my_nick):
        return False
    return any(contains_word(message.get("text", ""), word, ocr) for word in mention_words(profile))


def blacklist_action(message, rules):
    """"hide", "raw" или None. Если подходят несколько записей, «скрывать» главнее."""
    found = None
    nick = message.get("nick", "").strip().lower()
    text = message.get("text", "").lower()
    for rule in rules or []:
        value = str(rule.get("value", "")).strip().lower()
        if not value:
            continue
        if rule.get("kind") == "nick":
            hit = nick == value
        else:
            hit = value in text
        if hit:
            if rule.get("action") == "hide":
                return "hide"
            found = "raw"
    return found


def toggle_mention(profile, ask_nick):
    """Флажок «Подсвечивать обращения». Включение без ника в профиле спрашивает ник
    (ask_nick() -> текст или None). Не ответили — подсветка остаётся выключенной,
    в профиле ничего не меняется. Возвращает новое состояние флажка."""
    mention = profile.setdefault("mention", {"enabled": False, "words": []})
    if mention.get("enabled"):
        mention["enabled"] = False
        return False
    if not profile.get("my_nick", "").strip():
        nick = ask_nick()
        if not nick or not nick.strip():
            return False
        profile["my_nick"] = nick.strip()
    mention["enabled"] = True
    return True


def add_rule(profile, rule):
    """Новая запись чёрного списка (такую же второй раз не добавляем)."""
    rules = profile.setdefault("blacklist", [])
    same = [r for r in rules if r.get("kind") == rule["kind"]
            and str(r.get("value", "")).strip().lower() == rule["value"].strip().lower()]
    for old in same:
        rules.remove(old)
    rules.append(rule)
    return rules
