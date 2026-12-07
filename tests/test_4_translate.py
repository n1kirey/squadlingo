"""Перевод на выдуманных сообщениях: метки, язык по бою, кэш"""

import json
import os
import socket

import core
import translators
from helpers import FakeTranslator, Skip, equal, use_chain, use_fake_translator

PROFILE = {"name": "War Thunder", "my_language": "ru", "translator": "google", "protect": {}}


def message(nick, text):
    return {"nick": nick, "text": text, "enemy": False, "mode": ""}


def test_protected_translation():
    """Переводчик получает «[1]» вместо B и D5, в ответе они возвращаются"""
    fake = FakeTranslator({"jedziemy na [2], czołg w [1]": ("едем на [2], танк в [1]", "pl", 0.99)})
    use_fake_translator(fake)
    result = core.Core(PROFILE).process(message("Jan", "jedziemy na B, czołg w D5"))
    equal(result["translation"], "едем на B, танк в D5", "перевод")
    equal(result["lang"], "pl", "язык")


def test_battle_language():
    """Короткое неуверенное слово от нового игрока получает язык этого боя"""
    fake = FakeTranslator({"uwaga, czołg": ("осторожно, танк", "pl", 0.99),
                           "nie": ("нет", "no", 0.3)})
    use_fake_translator(fake)
    c = core.Core(PROFILE)
    c.process(message("Jan", "uwaga, czołg"))
    result = c.process(message("New", "nie"))
    equal(result["lang"], "pl", "язык")
    assert "язык по бою" in result["by"], f"нет пометки «язык по бою»: {result['by']!r}"


def test_sure_language_not_overridden():
    """Уверенно определённый язык фон боя не перебивает"""
    fake = FakeTranslator({"uwaga, czołg": ("осторожно, танк", "pl", 0.99),
                           "thanks": ("спасибо", "en", 0.99)})
    use_fake_translator(fake)
    c = core.Core(PROFILE)
    c.process(message("Jan", "uwaga, czołg"))
    equal(c.process(message("New", "thanks"))["lang"], "en", "язык")


def test_long_unsure_not_guessed():
    """Длинная неуверенная фраза не угадывается по бою, а помечается «язык не определён»"""
    fake = FakeTranslator({"uwaga, czołg": ("осторожно, танк", "pl", 0.99),
                           "xx yy zz": ("xx yy zz", "?", 0.2)})
    use_fake_translator(fake)
    c = core.Core(PROFILE)
    c.process(message("Jan", "uwaga, czołg"))
    equal(c.process(message("New", "xx yy zz"))["note"], "язык не определён", "пометка")


def test_cache_second_time():
    """Второй раз та же фраза берётся из кэша, переводчик не вызывается"""
    fake = FakeTranslator()
    use_fake_translator(fake)
    translators.translate("enemy behind the church", "en", "ru")
    translators.translate("enemy behind the church", "en", "ru")
    equal(len(fake.calls), 1, "вызовов переводчика")


def test_cache_key_language_and_translator():
    """В ключе кэша язык перевода и переводчик: другой язык или переводчик -> новый перевод"""
    fake = FakeTranslator()
    use_fake_translator(fake)
    translators.translate("hello", "en", "ru")
    translators.translate("hello", "en", "uk")
    use_chain(["mymemory"])
    translators.translate("hello", "en", "ru")
    use_chain(["google"])
    equal(len(fake.calls), 3, "вызовов переводчика")


def test_cache_on_disk_and_clear():
    """Кэш записывается на диск, очистка (после правки сленга) его опустошает"""
    fake = FakeTranslator()
    use_fake_translator(fake)
    translators.translate("go home", "en", "ru")
    translators.save_cache(force=True)
    with open(translators.CACHE_PATH, encoding="utf-8") as file:
        assert len(json.load(file)) >= 1, "кэш на диске пуст"
    translators.clear_cache()
    with open(translators.CACHE_PATH, encoding="utf-8") as file:
        equal(len(json.load(file)), 0, "записей после очистки")


def test_live_google():
    """Настоящий Google переводит «thank you» (нужен интернет)"""
    try:
        socket.create_connection(("translate.googleapis.com", 443), timeout=3).close()
    except OSError:
        raise Skip("нет интернета")
    import importlib
    import translator_google
    importlib.reload(translator_google)
    result = translator_google.translate("thank you", "en", "ru")
    assert "спасибо" in result["text"].lower(), f"перевод: {result['text']!r}"
