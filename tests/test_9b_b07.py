"""b0.7: ответ «Всем», режим разработчика, исправления по отчёту проверки"""

import json
import os
import socket
import tempfile
import zipfile

from PIL import Image

import core
import keystore
import logs
import main
import paths
import phone_server
import popups
import profile_share
import protect
import slang
import source_log
import source_screen
import translator_libre
import translators
import webapi
from helpers import FakeTranslator, equal, use_chain, use_fake_translator


def message(nick, text):
    return {"nick": nick, "text": text, "enemy": False, "mode": ""}


# ---------- ответ «Всем» ----------

def test_reply_language_for_all():
    """«Всем»: язык профиля в пустом бою, самый частый язык боя, при равенстве — язык профиля"""
    use_chain(["google"], skip_languages=["ru", "uk"])
    c = core.Core({"my_language": "ru"})
    equal(c.reply_language("en"), "en", "пустой бой")
    c.battle.extend(["pl", "pl", "pl", "de", "ru", "ru", "ru", "ru"])
    equal(c.reply_language("en"), "pl", "польского заметно больше (русский не считаем)")
    c.battle.extend(["de", "de"])
    equal(c.reply_language("en"), "en", "польский и немецкий почти поровну")


def test_recipients_all_first():
    """Окна F8 и F9 получают список, где первым идёт «Всем»"""
    class Window:
        messages = [message("Ivan", "a"), message("Bob", "b"), message("ivan", "c")]

    class Fake:
        profile = {"default_reply_language": "en"}
        core = core.Core({"my_language": "ru"})
        window = Window()

    result = main.App.recipients(Fake())
    equal([r["nick"] for r in result], ["Всем", "ivan", "Bob"], "получатели (ник без учёта регистра)")


def test_unknown_language_in_reply_list():
    """В окне ответа можно выбрать язык не из списка (итальянский)"""
    choices = popups.language_choices(["it"])
    assert "IT  it" in choices, choices
    equal(popups.code_from_choice("IT  it"), "it", "код")
    equal(popups.code_from_choice(popups.choice_from_code("pl")), "pl", "код из списка")


# ---------- режим разработчика и демо ----------

def test_developer_mode_off_by_default():
    """Меню «Инструменты» скрыто без "developer": true"""
    # Только во временной папке проверок: настоящий settings.json игрока не трогаем.
    assert paths.SETTINGS.startswith(paths.DATA) and "app_tests_" in paths.DATA, \
        f"проверка запущена не во временной папке: {paths.SETTINGS}"
    if os.path.exists(paths.SETTINGS):
        os.remove(paths.SETTINGS)
    equal(main.developer_mode(), False, "по умолчанию")
    main.save_settings({"developer": True})
    equal(main.developer_mode(), True, "включён в settings.json")
    os.remove(paths.SETTINGS)


def test_demo_hint_once():
    """Подсказка «Демо без игры» показывается один раз"""
    settings = {}
    equal(main.take_demo_hint(settings), True, "первый запуск")
    equal(main.take_demo_hint(settings), False, "второй запуск")
    equal(settings.get("demo_hint_shown"), True, "флаг в настройках")


# ---------- язык, метки, сленг ----------

def test_language_outside_list():
    """Итальянский (его нет в списке из 12 языков) не отбрасывается"""
    use_fake_translator(FakeTranslator({"ciao a tutti": ("всем привет", "it", 0.98)}))
    result = core.Core({"my_language": "ru"}).process(message("Marco", "ciao a tutti"))
    equal(result["lang"], "it", "язык")
    equal(result["translation"], "всем привет", "перевод")


def test_nick_case():
    """Ivan и ivan — один игрок: ручной выбор языка действует на оба написания"""
    c = core.Core({"my_language": "ru"})
    c.set_manual_language("Ivan", "pl")
    equal(c.language_of("ivan "), "pl", "язык")


def test_kanji_keeps_japanese():
    """Японская фраза из одних иероглифов не меняет японский на китайский"""
    use_fake_translator(FakeTranslator())
    c = core.Core({"my_language": "ru"})
    c.process(message("Taro", "こんにちは"))
    equal(c.process(message("Taro", "了解"))["lang"], "ja", "язык")


def test_article_a():
    """«A tank at B»: «A» — артикль; «go A», «A!», «A and B» — точка"""
    hidden, saved = protect.hide("A tank at B", {})
    equal(saved, {"1": "B"}, "A tank at B")
    for text in ("go A", "A!", "A and B"):
        hidden, saved = protect.hide(text, {})
        assert "A" in saved.values(), f"{text}: точка A не защищена ({hidden})"


def test_slang_punctuation_only():
    """Сообщение «???» не совпадает с сокращением из одних знаков"""
    equal(slang.whole({"?": "вопрос", "gg": "хорошая игра"}, "???"), None, "«???»")
    equal(slang.explain({"!!": "x"}, "go go"), [], "пояснения")


# ---------- журналы ----------

def test_log_rotation_keeps_old():
    """Журнал больше 2 МБ становится «.1», старый текст не теряется, хранится 3 копии"""
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "gamechat_raw.log")
    with open(path, "w", encoding="utf-8") as file:
        file.write("старая запись игрока\n" + "x" * 3000)
    logs.append(path, "новая\n", max_bytes=1000)
    with open(path + ".1", encoding="utf-8") as file:
        assert file.read().startswith("старая запись игрока"), "старый журнал потерян"
    with open(path, encoding="utf-8") as file:
        equal(file.read(), "новая\n", "новый журнал")
    for number in range(6):
        with open(path, "a", encoding="utf-8") as file:
            file.write("y" * 2000)
        logs.append(path, "z\n", max_bytes=1000)
    copies = sorted(n for n in os.listdir(folder) if n.startswith("gamechat_raw.log."))
    equal(copies, ["gamechat_raw.log.1", "gamechat_raw.log.2", "gamechat_raw.log.3"], "копии")


def test_rotating_log():
    """Журнал программы: запись идёт, при превышении размера файл сдвигается"""
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, paths.LOG_NAME)
    log = logs.RotatingLog(path, max_bytes=500)
    log.CHECK_EVERY = 5
    for _ in range(50):
        log.write("строка журнала\n")
    log.flush()
    assert os.path.exists(path + ".1"), "нет копии .1"
    assert os.path.getsize(path) < 2000, "журнал не ограничен"


# ---------- источники ----------

def test_broken_pattern_does_not_crash():
    """Битый шаблон строки: экран и лог-файл запускаются и говорят об ошибке"""
    screen = source_screen.ScreenSource({"screen": {"line_pattern": "(?P<nick>["}})
    assert "шаблон" in screen.describe(), screen.describe()
    log = source_log.LogFileSource({"log": {"path": "", "line_pattern": "(?P<nick>["}})
    log.read_new()
    assert "шаблон" in log.describe(), log.describe()


def test_ocr_error_not_retried_every_poll():
    """Ошибка запуска распознавания: следующая попытка не раньше чем через 30 секунд"""
    attempts = []

    class Broken:
        def __init__(self, *args, **kwargs):
            attempts.append(1)
            raise RuntimeError("нет модели")

    original = source_screen.ocr_engines.RapidOcrEngine
    source_screen.ocr_engines.RapidOcrEngine = Broken
    try:
        source = source_screen.ScreenSource({"screen": {}}, grab=lambda: Image.new("RGB", (100, 100)))
        for _ in range(5):
            source.poll(forced=True)
    finally:
        source_screen.ocr_engines.RapidOcrEngine = original
    equal(len(attempts), 1, "попыток запуска")
    assert "не запускается" in source.describe(), source.describe()


def test_reread_empty_crop():
    """Перечитывание пустого кусочка картинки не падает"""
    source = source_screen.ScreenSource({"screen": {}})
    box = (50, 50, 50, 50, "x", 0.1)
    equal(source.reread(Image.new("RGB", (10, 10)), box), box, "строка")


def test_log_rewritten_same_size():
    """Лог-файл переписан с тем же размером (другое начало) — читаем с начала"""
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "chat.log")
    first = "".join(f"Ivan: старое {i:03d}\n" for i in range(30))
    with open(path, "w", encoding="utf-8") as file:
        file.write(first)
    source = source_log.LogFileSource({"log": {"path": path}})
    equal(source.read_new(), [], "старое не показываем")
    second = "".join(f"Petr: новое! {i:02d}\n" for i in range(30))
    second = second[:len(first.encode("utf-8"))]
    with open(path, "w", encoding="utf-8") as file:
        file.write(second[:-1] + "\n")
    got = source.read_new()
    assert got and got[0]["nick"] == "Petr", f"переписанный файл не прочитан: {got[:2]}"


def test_log_utf16_from_middle():
    """utf-16: новые строки читаются и с середины файла (BOM не теряется)"""
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "chat16.log")
    with open(path, "w", encoding="utf-16") as file:
        file.write("Ivan: старое\n")
    source = source_log.LogFileSource({"log": {"path": path, "encoding": "utf-16"}})
    source.read_new()
    with open(path, "ab") as file:
        file.write("Bob: привет\n".encode("utf-16-le"))
    got = source.read_new()
    equal([(m["nick"], m["text"]) for m in got], [("Bob", "привет")], "сообщения")


# ---------- импорт профиля ----------

def package_with(profile):
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "p.profile")
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(profile_share.MARK, json.dumps({"format": profile_share.FORMAT}))
        archive.writestr("profile.json", json.dumps(profile))
    return path


def test_import_numbers_and_boxes():
    """Импорт: NaN и бесконечность, области вне 0..1 и порт 70000 не принимаются"""
    profile = {"name": "X", "font_size": float("nan"), "max_messages": float("inf"),
               "source": {"type": "screen", "url": "http://127.0.0.1:70000",
                          "screen": {"scale": float("nan"),
                                     "regions": [{"name": "плохая", "box": [0.5, 0.5, 0.2, 0.9]},
                                                 {"name": "за краем", "box": [0, 0, 1.5, 1]},
                                                 {"name": "хорошая", "box": [0.1, 0.5, 0.4, 0.9]}]}}}
    cleaned = profile_share.read_package(package_with(profile), check_patterns=False)["profile"]
    equal(cleaned["font_size"], 12, "размер шрифта")
    equal(cleaned["max_messages"], 30, "число сообщений")
    equal(cleaned["source"]["url"], profile_share.DEFAULT_URL, "порт")
    equal([r["name"] for r in cleaned["source"]["screen"]["regions"]], ["хорошая"], "области")
    assert "scale" not in cleaned["source"]["screen"] or cleaned["source"]["screen"]["scale"] == 2.5


# ---------- ключи, телефон, переводчики ----------

def test_keys_atomic_write():
    """Ключи: запись через временный файл, после записи он не остаётся"""
    keystore.put("deepl", "test-key-123")
    equal(keystore.get("deepl"), "test-key-123", "ключ")
    assert not os.path.exists(os.path.join(paths.DATA, "keys.json.tmp")), "остался временный файл"
    keystore.put("deepl", "")


def test_phone_bad_content_length():
    """Страница телефона: испорченный Content-Length не роняет сервер"""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = phone_server.PhoneServer(port, lambda action: None, lambda: {})
    server.start()
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
            connection.sendall(b"POST /login HTTP/1.1\r\nHost: x\r\nContent-Length: abc\r\n\r\n")
            answer = connection.recv(100).decode("latin-1")
        assert " 400 " in answer, answer
        with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
            connection.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
            assert " 200 " in connection.recv(100).decode("latin-1"), "сервер перестал отвечать"
    finally:
        server.stop()


def test_overlay_warning_per_game():
    """Предупреждение про оверлей: без упоминания War Thunder, если в профиле нет своего текста"""
    text = phone_server.overlay_warning("")
    assert "Gaijin" not in text and "War Thunder" not in text, text
    assert "Правила HD2" in phone_server.overlay_warning("Правила HD2"), "текст профиля"


def test_libre_empty_list():
    """LibreTranslate ответил пустым списком — понятная ошибка, а не падение"""
    original = webapi.request
    webapi.request = lambda *args, **kwargs: []
    try:
        translator_libre.translate("hi", "auto", "ru")
        raise AssertionError("ошибки нет")
    except translator_libre.TranslateError:
        pass
    finally:
        webapi.request = original


def test_fallback_not_cached():
    """Перевод запасного переводчика не остаётся в кэше навсегда"""
    fake = FakeTranslator({"hold the line": ("держите линию", "en", 0.99)})
    use_fake_translator(fake)
    use_chain(["mymemory", "google"])
    import translator_mymemory

    def broken(*args):
        raise RuntimeError("нет связи")
    translator_mymemory.translate = broken
    first = translators.translate("hold the line", "en", "ru")
    equal(first["fallback"], True, "перевёл запасной")
    equal(translators.cached("hold the line", "en", "ru"), None, "в кэше")
    translator_mymemory.translate = fake


def test_cache_key_has_ai_address():
    """Ключ кэша включает адрес ИИ и игру: сменили — переводим заново"""
    use_chain(["openai", "google"])
    old_game = translators.settings.game
    first = translators.cache_key("hi", "en", "ru")
    translators.settings.game = old_game + " (другая игра)"
    assert translators.cache_key("hi", "en", "ru") != first, "игра не в ключе"
    translators.settings.game = old_game
    use_chain(["google"])
