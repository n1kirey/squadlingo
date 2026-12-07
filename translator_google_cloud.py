# Переводчик Google Cloud Translation (официальный, нужен ключ API из Google Cloud).
# Ключ передаётся в заголовке, а не в адресе, чтобы он не попал в журналы.

import html

import webapi
from ui import t

TranslateError = webapi.TranslateError

URL = "https://translation.googleapis.com/language/translate/v2"
TO_GOOGLE = {"zh": "zh-CN"}


def translate(text, source_lang, target_lang, options=None, key="", timeout=10, **_):
    options = options or {}
    if not key:
        raise TranslateError(t("translators.no_key"))
    body = {"q": text, "target": TO_GOOGLE.get(target_lang, target_lang), "format": "text"}
    if source_lang != "auto":
        body["source"] = TO_GOOGLE.get(source_lang, source_lang)
    data = webapi.request(options.get("address") or URL, body,
                          headers={"X-goog-api-key": key}, timeout=timeout, keys=[key],
                          reasons={400: "google_cloud.400", 403: "google_cloud.403"})
    try:
        item = data["data"]["translations"][0]
    except (KeyError, IndexError, TypeError):
        raise TranslateError(t("web.unclear", name="Google Cloud")) from None
    detected = str(item.get("detectedSourceLanguage") or source_lang)
    detected = "zh" if detected.lower().startswith("zh") else detected.split("-")[0].lower()
    return {"text": html.unescape(item.get("translatedText", "")), "detected": detected,
            "confidence": 1.0 if source_lang != "auto" else 0.9}
