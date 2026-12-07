# Модуль «Переводчик»: бесплатный онлайн-перевод Google без ключа API.
#
# Используется тот же открытый адрес, что и у браузерного виджета Google
# (translate.googleapis.com, client=gtx). Ключ и регистрация не нужны.
# Плюсы: быстро, хорошо знает китайский и японский, заодно сообщает,
# какой язык он определил и насколько уверен.
# Минус: это неофициальный адрес, при очень частых запросах Google может
# временно отвечать ошибкой. Поэтому есть кэш: одинаковые фразы второй раз
# не отправляются.
#
# Главная функция: translate(текст, язык_источника, язык_цели).

import json
import urllib.parse
import urllib.request

URL = "https://translate.googleapis.com/translate_a/single"

# Google называет китайский "zh-CN", а мы просто "zh".
TO_GOOGLE = {"zh": "zh-CN"}
FROM_GOOGLE = {"zh-CN": "zh", "zh-TW": "zh", "iw": "he"}

class TranslateError(Exception):
    """Перевод не удался: нет интернета, Google не ответил и т.п."""


def translate(text, source_lang, target_lang):
    """Переводит текст.

    source_lang: код языка ("en", "zh"...) или "auto", чтобы Google определил сам.
    target_lang: на какой язык переводить ("ru").

    Возвращает словарь:
        {"text": перевод, "detected": код языка, "confidence": уверенность 0..1}
    """
    params = {
        "client": "gtx",
        "sl": TO_GOOGLE.get(source_lang, source_lang),
        "tl": TO_GOOGLE.get(target_lang, target_lang),
        "dt": "t",
        "dj": "1",
        "q": text,
    }
    address = URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0"})

    try:
        with urllib.request.urlopen(request, timeout=10) as answer:
            data = json.loads(answer.read().decode("utf-8"))
    except Exception as error:
        raise TranslateError(str(error))

    # Перевод приходит кусками по предложениям: склеиваем.
    pieces = [part.get("trans", "") for part in data.get("sentences", [])]
    translated = "".join(pieces).strip()

    detected = data.get("src", source_lang)
    detected = FROM_GOOGLE.get(detected, detected)

    # Уверенность Google сообщает только при "auto". При явном языке считаем 1.
    confidence = data.get("confidence", 1.0)
    if confidence is None:
        confidence = 1.0

    # Кэш переводов — один общий, в translators.py (с замком и на диске).
    return {"text": translated, "detected": detected, "confidence": float(confidence)}
