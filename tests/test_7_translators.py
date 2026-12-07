"""Свои переводчики: запросы, ошибки, ключи, цепочка, лимит, контекст (через подставной сервер)"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import core
import keystore
import paths
import translators
from helpers import FakeTranslator, equal, use_chain, use_fake_translator

KEY = "secret-key-12345:fx"


class FakeService:
    """Подставной сервер на 127.0.0.1: отвечает как DeepL, Google Cloud, Microsoft,
    LibreTranslate и ИИ. Записывает, что ему прислали."""

    def __init__(self):
        self.requests = []
        self.status = 200          # какой код ответа отдавать
        self.reply = None          # что ответить (иначе — по адресу, как настоящий сервис)
        service = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                service.requests.append({"path": self.path, "headers": dict(self.headers),
                                         "body": json.loads(body or b"null")})
                answer = service.reply if service.reply is not None else service.answer(self.path)
                if service.status != 200:
                    answer = {"message": "error with key " + KEY}   # ключ в ответе не должен дойти до окна
                data = json.dumps(answer, ensure_ascii=False).encode("utf-8")
                self.send_response(service.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def answer(self, path):
        if path.startswith("/deepl"):
            return {"translations": [{"detected_source_language": "EN", "text": "танк за домом"}]}
        if path.startswith("/google"):
            return {"data": {"translations": [{"translatedText": "танк за домом", "detectedSourceLanguage": "en"}]}}
        if path.startswith("/ms"):
            return [{"detectedLanguage": {"language": "en", "score": 0.98},
                     "translations": [{"text": "танк за домом", "to": "ru"}]}]
        if path.startswith("/libre"):
            return {"translatedText": "танк за домом", "detectedLanguage": {"confidence": 92, "language": "en"}}
        return {"choices": [{"message": {"content": "танк за домом"}}]}

    def last(self):
        return self.requests[-1]


SERVICE = FakeService()


def setup(name, options, key=KEY, **changes):
    use_chain([name], **changes)
    config = translators.settings.config
    config["options"][name] = options
    translators.set_config(config)
    keystore.put(name, key)
    translators.clear_cache()
    SERVICE.status, SERVICE.reply = 200, None


def test_dpapi_keys():
    """Ключ хранится зашифрованным (DPAPI) и читается обратно"""
    keystore.put("deepl", KEY)
    equal(keystore.get("deepl"), KEY, "ключ после чтения")
    with open(paths.DATA + "/keys.json", encoding="utf-8") as file:
        assert KEY not in file.read(), "ключ лежит в файле открытым текстом"


def test_deepl():
    """DeepL: ключ в заголовке, языки EN → RU, ответ понят"""
    setup("deepl", {"address": SERVICE.url + "/deepl"})
    result = translators.translate("tank behind the house", "en", "ru")
    request = SERVICE.last()
    equal(request["headers"].get("Authorization"), "DeepL-Auth-Key " + KEY, "заголовок ключа")
    equal(request["body"]["target_lang"], "RU", "язык перевода")
    equal(request["body"]["source_lang"], "EN", "язык оригинала")
    equal(result["text"], "танк за домом", "перевод")


def test_google_cloud():
    """Google Cloud: ключ в заголовке (не в адресе), ответ понят"""
    setup("google_cloud", {"address": SERVICE.url + "/google"})
    result = translators.translate("tank behind the house", "auto", "ru")
    request = SERVICE.last()
    equal(request["headers"].get("X-Goog-Api-Key") or request["headers"].get("X-goog-api-key"), KEY, "ключ")
    assert KEY not in request["path"], "ключ попал в адрес"
    equal((result["text"], result["detected"]), ("танк за домом", "en"), "перевод и язык")


def test_microsoft():
    """Microsoft: ключ и регион в заголовках, ответ понят"""
    setup("microsoft", {"address": SERVICE.url + "/ms", "region": "westeurope"})
    result = translators.translate("tank behind the house", "auto", "ru")
    request = SERVICE.last()
    equal(request["headers"].get("Ocp-Apim-Subscription-Region"), "westeurope", "регион")
    assert "to=ru" in request["path"], request["path"]
    equal((result["text"], result["detected"]), ("танк за домом", "en"), "перевод и язык")


def test_libre():
    """LibreTranslate: адрес /translate, ключ в теле, ответ понят"""
    setup("libre", {"address": SERVICE.url + "/libre"})
    result = translators.translate("tank behind the house", "auto", "ru")
    equal(SERVICE.last()["path"], "/libre/translate", "адрес")
    equal(SERVICE.last()["body"]["api_key"], KEY, "ключ")
    equal(result["text"], "танк за домом", "перевод")


def test_openai():
    """ИИ (OpenAI-совместимый): модель, ключ Bearer, игра из профиля, «коротко»"""
    setup("openai", {"address": SERVICE.url, "model": "test-model", "short": True})
    translators.settings.game = "Helldivers 2"
    result = translators.translate("tank behind the house", "en", "ru")
    request = SERVICE.last()
    equal(request["path"], "/v1/chat/completions", "адрес")
    equal(request["body"]["model"], "test-model", "модель")
    equal(request["headers"].get("Authorization"), "Bearer " + KEY, "ключ")
    system = request["body"]["messages"][0]["content"]
    assert "Helldivers 2" in system and "briefly" in system, system
    equal(result["text"], "танк за домом", "перевод")


def test_errors_are_clear():
    """Ошибки понятны: 403 → неверный ключ, 456 → лимит, 404 → нет модели, адрес не отвечает"""
    cases = [("deepl", {"address": SERVICE.url + "/deepl"}, 403, "неверный ключ"),
             ("deepl", {"address": SERVICE.url + "/deepl"}, 456, "закончился лимит"),
             ("microsoft", {"address": SERVICE.url + "/ms"}, 401, "неверный ключ"),
             ("openai", {"address": SERVICE.url, "model": "x"}, 404, "нет такой модели")]
    for name, options, status, expected in cases:
        setup(name, options)
        SERVICE.status = status
        ok, text = translators.check(name, options, KEY)
        assert not ok and expected in text, f"{name} {status}: {text!r}"
        assert KEY not in text, f"ключ попал в текст ошибки: {text!r}"
    setup("libre", {"address": "http://127.0.0.1:1"})
    ok, text = translators.check("libre", {"address": "http://127.0.0.1:1"}, "")
    assert not ok and "не отвечает" in text, text


def test_no_key():
    """Без ключа DeepL сразу пишет «нет ключа»"""
    ok, text = translators.check("deepl", {}, "")
    assert not ok and "нет ключа" in text, text


def test_chain_fallback_and_order():
    """Цепочка: DeepL с ошибкой -> следующий (Google); порядок из настроек"""
    use_fake_translator(FakeTranslator())
    setup("deepl", {"address": SERVICE.url + "/deepl"})
    use_chain(["deepl", "google"])
    SERVICE.status = 403
    result = translators.translate("hello there", "en", "ru")
    equal((result["by"], result["fallback"]), ("google", True), "кто перевёл")
    equal(translators.chain(), ["deepl", "google"], "порядок")


def test_daily_limit():
    """Дневной лимит: после него DeepL пропускается, переводит бесплатный"""
    use_fake_translator(FakeTranslator())
    setup("deepl", {"address": SERVICE.url + "/deepl"})
    use_chain(["deepl", "google"], limits={"deepl": 30})
    if os.path.exists(translators.usage_path()):
        os.remove(translators.usage_path())        # счёт за сегодня с нуля
    first = translators.translate("tank behind the house", "en", "ru")
    second = translators.translate("enemy on the left side now", "en", "ru")
    equal(first["by"], "deepl", "первый перевод")
    equal(second["by"], "google", "после лимита")
    assert translators.usage_today().get("deepl", 0) > 0, "счётчик не вырос"


def test_context_not_cached():
    """Перевод с контекстом (ИИ) не берётся из кэша и не кладётся в него"""
    setup("openai", {"address": SERVICE.url, "model": "m", "context": 2})
    before = len(SERVICE.requests)
    translators.translate("go", "en", "ru", context=["Ivan: help", "Bob: where"])
    translators.translate("go", "en", "ru", context=["Ivan: help", "Bob: where"])
    equal(len(SERVICE.requests) - before, 2, "запросов к ИИ")
    assert "Ivan: help" in SERVICE.last()["body"]["messages"][0]["content"], "контекст не передан"


def test_skip_languages():
    """«Не переводить»: русский и украинский показываются как есть; ручной выбор перебивает"""
    fake = FakeTranslator()
    use_fake_translator(fake)
    use_chain(["google"], skip_languages=["ru", "uk"])
    c = core.Core({"my_language": "en"})
    result = c.process({"nick": "Taras", "text": "Увага на карту!", "enemy": False, "mode": ""})
    equal((result["lang"], result["translation"]), ("uk", None), "украинский без перевода")
    equal(len(fake.calls), 0, "запросов к переводчику")
    c.set_manual_language("Taras", "uk")
    result = c.process({"nick": "Taras", "text": "Увага на карту!", "enemy": False, "mode": ""})
    assert result["translation"], "ручной выбор языка не перебил «не переводить»"


def test_migration():
    """Настройка локальной модели из старого профиля переносится в «ИИ»"""
    config = translators.migrate_from_profile(
        {"translator": "auto", "local_model": {"enabled": True, "address": "http://localhost:1234", "model": "qwen"}})
    equal(config["options"]["openai"]["model"], "qwen", "модель")
    equal(config["enabled"].get("openai"), True, "включён")
    equal(translators.with_defaults(config)["order"][0], "openai", "первый в цепочке")
