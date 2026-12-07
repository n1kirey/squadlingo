# Переводчик MyMemory: официальный бесплатный сервис без ключа и регистрации.
# Лимит без регистрации около 5000 символов в день с одного IP,
# поэтому он используется как запасной.
#
# Главная функция: translate(текст, язык_источника, язык_цели).

import json
import urllib.parse
import urllib.request
from ui import t

URL = "https://api.mymemory.translated.net/get"

# MyMemory пишет китайский как "zh-CN".
TO_SERVICE = {"zh": "zh-CN", "auto": "autodetect"}

# Так MyMemory сообщает о проблемах прямо в тексте перевода.
WARNINGS = ("MYMEMORY WARNING", "QUERY LENGTH LIMIT", "INVALID LANGUAGE PAIR",
            "PLEASE SELECT TWO DISTINCT LANGUAGES", "NO QUERY SPECIFIED")


class TranslateError(Exception):
    """Перевод не удался."""


def translate(text, source_lang, target_lang, timeout=10):
    """Возвращает {"text": перевод, "detected": код языка, "confidence": 0..1}."""
    params = {
        "q": text,
        "langpair": TO_SERVICE.get(source_lang, source_lang) + "|" + TO_SERVICE.get(target_lang, target_lang),
    }
    address = URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            data = json.loads(answer.read().decode("utf-8"))
    except Exception as error:
        raise TranslateError(str(error))

    if str(data.get("responseStatus")) != "200" or data.get("quotaFinished"):
        raise TranslateError(str(data.get("responseDetails") or t("mymemory.refused")))

    result = data.get("responseData") or {}
    translated = (result.get("translatedText") or "").strip()
    if any(warning in translated.upper() for warning in WARNINGS):
        raise TranslateError(translated[:100])

    detected = result.get("detectedLanguage") or source_lang
    detected = "zh" if str(detected).lower().startswith("zh") else str(detected).split("-")[0].lower()

    # Уверенность определения языка MyMemory не сообщает. При явном языке считаем 1,
    # при автоопределении ставим 0.8 (выше порога «не определён» в core.py).
    confidence = 1.0 if source_lang != "auto" else 0.8
    return {"text": translated, "detected": detected, "confidence": confidence}
