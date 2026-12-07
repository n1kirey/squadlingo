# Переводчик LibreTranslate (свой сервер или сервис по адресу; ключ — если сервер требует).
# Свой сервер обычно на http://localhost:5000.

import webapi
from ui import t

TranslateError = webapi.TranslateError

TO_LIBRE = {"zh": "zh-Hans"}


def translate(text, source_lang, target_lang, options=None, key="", timeout=10, **_):
    options = options or {}
    address = (options.get("address") or "http://localhost:5000").strip().rstrip("/")
    if not address.endswith("/translate"):
        address += "/translate"
    body = {"q": text, "source": "auto" if source_lang == "auto" else TO_LIBRE.get(source_lang, source_lang),
            "target": TO_LIBRE.get(target_lang, target_lang), "format": "text"}
    if key:
        body["api_key"] = key
    data = webapi.request(address, body, timeout=timeout, keys=[key],
                          reasons={400: "libre.400", 403: "deepl.403"})
    if not isinstance(data, dict):
        raise TranslateError(t("web.unclear", name="LibreTranslate"))      # например, пустой список []
    if "translatedText" not in data:
        raise TranslateError(str(data.get("error") or t("web.unclear", name="LibreTranslate")))
    found = data.get("detectedLanguage") or {}
    if isinstance(found, list):
        found = found[0] if found else {}
    if not isinstance(found, dict):
        found = {}
    detected = str(found.get("language") or source_lang)
    detected = "zh" if detected.lower().startswith("zh") else detected.split("-")[0].lower()
    confidence = float(found.get("confidence", 90)) / 100 if source_lang == "auto" else 1.0
    return {"text": data["translatedText"], "detected": detected, "confidence": confidence}
