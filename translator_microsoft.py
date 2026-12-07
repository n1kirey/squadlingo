# Переводчик Microsoft Translator (Azure AI Translator, нужны ключ и регион ресурса).
# Бесплатный тариф F0 — 2 миллиона символов в месяц.

import urllib.parse

import webapi
from ui import t

TranslateError = webapi.TranslateError

URL = "https://api.cognitive.microsofttranslator.com/translate"
TO_MS = {"zh": "zh-Hans"}
# Причины ошибок: ключи надписей в lang/ui_*.json.
REASONS = {401: "microsoft.401", 403: "microsoft.403", 429: "microsoft.429"}


def translate(text, source_lang, target_lang, options=None, key="", timeout=10, **_):
    options = options or {}
    if not key:
        raise TranslateError(t("translators.no_key"))
    params = {"api-version": "3.0", "to": TO_MS.get(target_lang, target_lang)}
    if source_lang != "auto":
        params["from"] = TO_MS.get(source_lang, source_lang)
    headers = {"Ocp-Apim-Subscription-Key": key}
    if options.get("region", "").strip():
        headers["Ocp-Apim-Subscription-Region"] = options["region"].strip()
    url = (options.get("address") or URL) + "?" + urllib.parse.urlencode(params)
    data = webapi.request(url, [{"Text": text}], headers=headers, timeout=timeout,
                          keys=[key], reasons=REASONS)
    try:
        item = data[0]
        translated = item["translations"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise TranslateError(t("web.unclear", name="Microsoft")) from None
    found = item.get("detectedLanguage") or {}
    detected = str(found.get("language") or source_lang)
    detected = "zh" if detected.lower().startswith("zh") else detected.split("-")[0].lower()
    confidence = float(found.get("score", 0.9)) if source_lang == "auto" else 1.0
    return {"text": translated, "detected": detected, "confidence": confidence}
