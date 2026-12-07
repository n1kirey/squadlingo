# Переводчик DeepL (бесплатный тариф DeepL API Free, нужен ключ).
# Ключ бесплатного тарифа заканчивается на ":fx" и работает с api-free.deepl.com,
# платный — с api.deepl.com. Адрес выбирается по ключу сам.
# Бесплатный лимит — 500 000 символов в месяц.

import webapi
from ui import t

TranslateError = webapi.TranslateError

FREE_URL = "https://api-free.deepl.com/v2/translate"
PRO_URL = "https://api.deepl.com/v2/translate"

# Наши коды -> коды DeepL. Английский и португальский как язык перевода требуют вариант.
SOURCE = {"zh": "ZH"}
TARGET = {"en": "EN-US", "pt": "PT-BR", "zh": "ZH-HANS"}
# Причины ошибок: ключи надписей в lang/ui_*.json.
REASONS = {403: "deepl.403", 456: "deepl.456", 429: "deepl.429"}


def url_for(key, options):
    if options.get("address"):
        return options["address"]            # для проверок с подставным сервером
    return FREE_URL if key.endswith(":fx") else PRO_URL


def translate(text, source_lang, target_lang, options=None, key="", timeout=10, **_):
    options = options or {}
    if not key:
        raise TranslateError(t("translators.no_key"))
    body = {"text": [text], "target_lang": TARGET.get(target_lang, target_lang.upper())}
    if source_lang != "auto":
        body["source_lang"] = SOURCE.get(source_lang, source_lang.upper())
    data = webapi.request(url_for(key, options), body,
                          headers={"Authorization": "DeepL-Auth-Key " + key},
                          timeout=timeout, keys=[key], reasons=REASONS)
    try:
        item = data["translations"][0]
    except (KeyError, IndexError, TypeError):
        raise TranslateError(t("web.unclear", name="DeepL")) from None
    detected = str(item.get("detected_source_language") or source_lang).split("-")[0].lower()
    return {"text": item.get("text", ""), "detected": detected,
            "confidence": 1.0 if source_lang != "auto" else 0.9}
