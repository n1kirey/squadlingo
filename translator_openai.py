# Переводчик «ИИ (OpenAI-совместимый API)».
#
# Подходит для всего, что отвечает в формате OpenAI /v1/chat/completions:
#   Ollama     — адрес http://localhost:11434, ключ не нужен;
#   LM Studio  — адрес http://localhost:1234, ключ не нужен;
#   облачные сервисы с таким API — их адрес и ваш ключ.
# Локальные модели работают на вашем компьютере, текст в интернет не уходит.
#
# Главная функция: translate(текст, язык_источника, язык_цели, options, key, timeout, ...).

import re

import languages
import webapi
from ui import t

TranslateError = webapi.TranslateError

PRESETS = {
    "Ollama": "http://localhost:11434",
    "LM Studio": "http://localhost:1234",
}


def api_url(address):
    """'http://localhost:11434' -> 'http://localhost:11434/v1/chat/completions'."""
    address = address.strip().rstrip("/")
    if address.endswith("/chat/completions"):
        return address
    if not address.endswith("/v1"):
        address += "/v1"
    return address + "/chat/completions"


def language_name_en(code):
    """Название языка по-английски: так маленькие модели понимают лучше."""
    names = {"ru": "Russian", "uk": "Ukrainian", "en": "English", "zh": "Chinese",
             "ja": "Japanese", "ko": "Korean", "de": "German", "pl": "Polish",
             "tr": "Turkish", "es": "Spanish", "fr": "French", "pt": "Portuguese"}
    return names.get(code, code)


def build_prompt(source_lang, target_lang, game="War Thunder", hints=None, short=False, context=None):
    """Инструкция для модели."""
    target = language_name_en(target_lang)
    if source_lang == "auto":
        task = (f"Detect the language of the message and translate it into {target}.\n"
                f"Answer in exactly two lines:\n"
                f"LANG: <two-letter ISO 639-1 code of the message language>\n"
                f"TEXT: <translation>")
    else:
        task = (f"Translate the message from {language_name_en(source_lang)} into {target}.\n"
                f"Answer with the translation only.")
    system = (f"You translate chat messages from the online game {game}. "
              "Keep nicknames, numbers, map letters (A, B, C) and placeholders "
              "like [1] exactly as they are. Explain nothing. " + task)
    if short:
        system += "\nTranslate briefly and informally, like players write in an in-game chat."
    if hints:
        # Значения сокращений из словаря игрока (по-русски) — подсказка модели.
        system += "\nGame slang used in this message (meaning in Russian): " + "; ".join(hints)
    if context:
        # Последние сообщения чата — только чтобы понять смысл, переводить их не нужно.
        system += ("\nPrevious chat messages (for context only, do not translate them):\n"
                   + "\n".join(context))
    return system


def translate(text, source_lang, target_lang, options=None, key="", timeout=4,
              game="War Thunder", hints=None, context=None):
    """Возвращает {"text": перевод, "detected": код языка, "confidence": 0..1}.
    options: {"address", "model", "short"}. context: ['Ivan: help', ...] или None."""
    options = options or {}
    model = options.get("model", "").strip()
    if not model:
        raise TranslateError(t("ai.no_model"))
    system = build_prompt(source_lang, target_lang, game, hints, options.get("short"), context)
    headers = {"Authorization": "Bearer " + key} if key else {}
    data = webapi.request(api_url(options.get("address") or PRESETS["Ollama"]), {
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": text}],
        "temperature": 0,
        "max_tokens": 200,          # короткий ответ: чат, а не сочинение
        "stream": False,
    }, headers=headers, timeout=timeout, keys=[key])
    try:
        reply = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise TranslateError(t("ai.unclear")) from None

    # Некоторые модели сначала «думают» в <think>...</think>: это убираем.
    reply = re.sub(r"<think>.*?</think>", "", reply, flags=re.S).strip()

    if source_lang != "auto":
        return {"text": reply.strip().strip('"'), "detected": source_lang, "confidence": 1.0}

    lang = re.search(r"LANG:\s*([A-Za-z]{2})", reply)
    found = re.search(r"TEXT:\s*(.+)", reply, flags=re.S)
    if not found:
        raise TranslateError(t("ai.bad_format", reply=reply[:80]))
    detected = lang.group(1).lower() if lang else "?"
    confidence = 0.85 if detected in languages.LANGUAGES else 0.5
    return {"text": found.group(1).strip().strip('"'), "detected": detected, "confidence": confidence}
