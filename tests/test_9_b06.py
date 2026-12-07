"""b0.6: экспорт и импорт профилей, проверка шаблонов, обратный перевод, подсветка, чёрный список"""

import json
import os
import shutil
import tempfile
import zipfile

import core
import filters
import paths
import profile_share
import regex_check
import source_screen
from helpers import FakeTranslator, equal, use_fake_translator

HANGING = r"^(?P<nick>(a+)+)$(?P<text>)"          # «зависает» на строке из многих «a»


def message(nick, text, own=False):
    return {"nick": nick, "text": text, "enemy": False, "mode": "", "own": own}


def default_profile(name="war_thunder.json"):
    with open(os.path.join(paths.bundled("profiles"), name), encoding="utf-8") as file:
        return json.load(file)


def personal_profile():
    """Профиль с личными данными игрока, которые не должны попасть в экспорт."""
    profile = default_profile()
    profile.update(my_nick="n1kirey", screen_warning_accepted=True, back_translation=True,
                   mention={"enabled": True, "words": ["никирей"]},
                   blacklist=[{"kind": "nick", "value": "Spammer", "action": "hide"}],
                   local_model={"enabled": True, "address": "http://192.168.1.5:11434", "model": "x"})
    profile["source"]["log"] = {"path": "C:\\Users\\Player\\secret\\chat.log", "encoding": "utf-8"}
    profile["display"]["monitor"] = 2
    return profile


def make_package(folder, parts, name="test.profile"):
    """Свой файл профиля: parts {имя файла: данные (dict/list) или bytes}."""
    path = os.path.join(folder, name)
    with zipfile.ZipFile(path, "w") as archive:
        for part, value in parts.items():
            data = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False)
            archive.writestr(part, data)
    return path


def good_parts(profile=None):
    return {profile_share.MARK: {"format": profile_share.FORMAT, "version": 1},
            "profile.json": profile or default_profile(),
            "phrases.json": [{"text": "Еду на A"}, {"folder": "Тактика", "items": [{"text": "Держим B"}]}],
            "slang.json": {"rtb": "вернуться на базу"}}


def expect_problem(path, words, check_patterns=True):
    try:
        profile_share.read_package(path, check_patterns=check_patterns)
    except profile_share.ImportProblem as problem:
        assert words in str(problem), f"причина «{problem}», ожидалось со словами «{words}»"
        return
    raise AssertionError("файл принят, а должен быть отклонён")


def fresh_profiles():
    """Чистая папка профилей с профилями по умолчанию."""
    shutil.rmtree(paths.PROFILES, ignore_errors=True)
    shutil.rmtree(os.path.join(paths.DATA, "backup_profiles"), ignore_errors=True)
    shutil.copytree(paths.bundled("profiles"), paths.PROFILES)


# ---------- экспорт и импорт ----------

def test_export_without_personal():
    """Экспорт: в файле нет ника, ключей, чёрного списка, путей и адреса локальной модели"""
    folder = tempfile.mkdtemp()
    target = os.path.join(folder, "wt.profile")
    profile_share.export(personal_profile(), [{"text": "привет"}], {"gg": "хорошая игра"}, target, "b0.6")
    with zipfile.ZipFile(target) as archive:
        names = set(archive.namelist())
        raw = archive.read("profile.json").decode("utf-8")
    equal(names, {profile_share.MARK, "profile.json", "phrases.json", "slang.json"}, "файлы в архиве")
    for secret in ("n1kirey", "никирей", "Spammer", "192.168.1.5", "secret", "chat.log",
                   "screen_warning_accepted", "display", "api_key", "\"keys\""):
        assert secret not in raw, f"в экспорт попало «{secret}»"


def test_import_good_file():
    """Импорт: свой экспорт читается, видно название, источник, процесс и сколько фраз и сленга"""
    folder = tempfile.mkdtemp()
    target = os.path.join(folder, "wt.profile")
    profile_share.export(personal_profile(), good_parts()["phrases.json"], {"gg": "хорошая игра"}, target)
    package = profile_share.read_package(target)
    equal(package["summary"], {"name": "War Thunder", "source": "локальный адрес игры",
                               "process": "aces.exe", "phrases": 2, "slang": 1}, "что внутри")


def test_import_broken_file():
    """Импорт: испорченный файл (не zip) отклоняется с понятной причиной"""
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "broken.profile")
    with open(path, "wb") as file:
        file.write(b"PK\x03\x04 this is not a real zip" * 10)
    expect_problem(path, "повреждён")
    path = make_package(folder, dict(good_parts(), **{"profile.json": b"{not json"}), "badjson.profile")
    expect_problem(path, "испорчен")
    parts = good_parts()
    del parts[profile_share.MARK]
    expect_problem(make_package(folder, parts, "nomark.profile"), "не профиль игры")


def test_import_too_big():
    """Импорт: слишком большой файл и слишком большой файл внутри отклоняются"""
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "big.profile")
    with open(path, "wb") as file:
        file.write(os.urandom(profile_share.MAX_FILE + 1000))
    expect_problem(path, "слишком большой")
    # Маленький архив, который распаковывается в огромный файл.
    parts = good_parts()
    parts["slang.json"] = b" " * (profile_share.MAX_PART + 10)
    path = os.path.join(folder, "bomb.profile")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for part, value in parts.items():
            archive.writestr(part, value if isinstance(value, bytes) else json.dumps(value))
    assert os.path.getsize(path) < profile_share.MAX_FILE, "архив должен быть маленьким"
    expect_problem(path, "слишком большой")


def test_import_extra_files_and_paths():
    """Импорт: лишние файлы и пути вида «..\\» внутри архива не принимаются"""
    folder = tempfile.mkdtemp()
    for extra in ("../keys.json", "..\\keys.json", "sub/profile.json", "run.bat"):
        parts = dict(good_parts(), **{extra: {"x": 1}})
        expect_problem(make_package(folder, parts, "extra.profile"), "лишний файл")


def test_import_cleans_profile():
    """Импорт: чужой адрес War Thunder, имена файлов, ник и лишние поля из файла не берутся"""
    folder = tempfile.mkdtemp()
    profile = default_profile()
    profile.update(my_nick="Чужой", phrases_file="..\\..\\keys.json", slang_file="C:\\Windows\\x.json",
                   evil={"run": "calc.exe"}, process="..\\..\\evil.exe")
    profile["source"]["url"] = "http://evil.example.com:8111"
    package = profile_share.read_package(make_package(folder, good_parts(profile)))
    cleaned = package["profile"]
    equal(cleaned["source"]["url"], profile_share.DEFAULT_URL, "адрес игры")
    for key in ("my_nick", "phrases_file", "slang_file", "evil"):
        assert key not in cleaned, f"поле {key} не должно попасть в профиль"
    equal(cleaned["process"], "", "имя процесса с путём")


def test_import_bad_pattern():
    """Импорт: шаблон строки с ошибкой отклоняется"""
    folder = tempfile.mkdtemp()
    profile = default_profile("helldivers_2.json")
    profile["source"]["screen"]["line_pattern"] = r"(?P<nick>[^:]+:(?P<text>.*"
    expect_problem(make_package(folder, good_parts(profile)), "ошибка в выражении")


def test_import_hanging_pattern():
    """Импорт: «зависающий» шаблон строки отклоняется (пробный разбор ограничен по времени)"""
    folder = tempfile.mkdtemp()
    profile = default_profile("helldivers_2.json")
    profile["source"]["screen"]["line_pattern"] = HANGING
    expect_problem(make_package(folder, good_parts(profile)), "дольше")


def test_install_new_and_replace():
    """Импорт: новая игра — свои файлы; та же игра — «добавить как новую» или «заменить» с копией"""
    fresh_profiles()
    folder = tempfile.mkdtemp()
    # Новая игра.
    profile = default_profile()
    profile["name"] = "Моя Игра"
    package = profile_share.read_package(make_package(folder, good_parts(profile)), check_patterns=False)
    name = profile_share.install(package, "new")
    equal(name, "Моя Игра", "название")
    assert paths.games()[name].endswith(".json"), "профиль не появился"
    # Та же игра ещё раз как новая -> «Моя Игра (2)».
    equal(profile_share.install(package, "new"), "Моя Игра (2)", "второе название")

    # Заменить War Thunder: копия старого, личное остаётся.
    with open(paths.profile_path("War Thunder"), encoding="utf-8") as file:
        old = json.load(file)
    old.update(my_nick="n1kirey", blacklist=[{"kind": "nick", "value": "x", "action": "raw"}])
    with open(paths.profile_path("War Thunder"), "w", encoding="utf-8") as file:
        json.dump(old, file)
    imported = default_profile()
    imported["font_size"] = 20
    package = profile_share.read_package(make_package(folder, good_parts(imported), "wt.profile"),
                                         check_patterns=False)
    equal(profile_share.install(package, "replace"), "War Thunder", "название")
    with open(paths.profile_path("War Thunder"), encoding="utf-8") as file:
        new = json.load(file)
    equal(new["font_size"], 20, "новое значение из файла")
    equal(new["my_nick"], "n1kirey", "ник игрока остался")
    equal(len(new["blacklist"]), 1, "чёрный список остался")
    backups = os.listdir(os.path.join(paths.DATA, "backup_profiles"))
    assert backups, "нет копии старого профиля"
    copied = os.listdir(os.path.join(paths.DATA, "backup_profiles", backups[0]))
    assert "war_thunder.json" in copied and "war_thunder_slang.json" in copied, f"в копии: {copied}"
    with open(os.path.join(paths.PROFILES, new["slang_file"]), encoding="utf-8") as file:
        equal(json.load(file), {"rtb": "вернуться на базу"}, "сленг из файла")
    fresh_profiles()


# ---------- проверка шаблонов ----------

def test_pattern_check():
    """Шаблон строки: обычный принимается, с ошибкой, без групп и «зависающий» — нет"""
    equal(regex_check.check(source_screen.DEFAULTS["line_pattern"]), None, "шаблон по умолчанию")
    assert "ошибка" in regex_check.check(r"(?P<nick>[a-z"), "ошибка не найдена"
    assert "нужны группы" in regex_check.check(r"(?P<nick>\w+): .*"), "нет проверки групп"
    reason = regex_check.check(r"(?P<nick>\w*\w*\w*)x(?P<text>.*)")
    assert reason and "дольше" in reason, f"«зависающий» шаблон принят: {reason}"


# ---------- обратный перевод ----------

def test_back_translation():
    """Обратный перевод ответа: переводится на наш язык; ответ на нашем языке — без перевода"""
    fake = FakeTranslator({"Hold B": ("Держите B", "en", 1.0)})
    use_fake_translator(fake)
    c = core.Core({"name": "War Thunder", "my_language": "ru"})
    equal(c.back_translate("Hold B", "en"), "Держите B", "обратный перевод")
    equal(fake.calls[-1][1:], ("en", "ru"), "направление перевода")
    equal(c.back_translate("Держим B", "ru"), None, "свой язык")


# ---------- подсветка обращений ----------

def test_mention_off_by_default():
    """Подсветка обращений по умолчанию выключена"""
    for name in ("war_thunder.json", "helldivers_2.json"):
        profile = default_profile(name)
        assert not profile.get("mention", {}).get("enabled"), f"включена в {name}"
        profile["my_nick"] = "Bob"
        assert not filters.is_mention(message("Ann", "Bob help"), profile), "подсветка без флажка"


def test_mention_rules():
    """Подсветка: целым словом, без регистра, свои варианты, ошибки OCR, свои сообщения — нет"""
    profile = {"my_nick": "Bob1", "mention": {"enabled": True, "words": ["Бобик"]}}
    yes = ["bob1 help", "help BOB1!", "@Bob1 come", "бобик, сюда"]
    no = ["Bob1cat here", "xbob1", "nothing"]
    for text in yes:
        assert filters.is_mention(message("Ann", text), profile), f"не подсвечено: {text}"
    for text in no:
        assert not filters.is_mention(message("Ann", text), profile), f"лишняя подсветка: {text}"
    assert not filters.is_mention(message("Bob1", "Bob1 here"), profile), "своё сообщение подсвечено"
    assert not filters.is_mention(message("Me", "Bob1", own=True), profile), "своё сообщение подсвечено"
    # Экран: OCR прочитал «Bobl» вместо «Bob1» и «B0b1».
    assert filters.is_mention(message("Ann", "Bobl help"), profile, ocr=True), "OCR 1/l"
    assert filters.is_mention(message("Ann", "B0b1 help"), profile, ocr=True), "OCR 0/O"
    assert not filters.is_mention(message("Ann", "Bobl help"), profile, ocr=False), "без OCR так нельзя"


def test_mention_needs_nick():
    """Флажок подсветки: без ника спрашивает; закрыли окно без ответа — остаётся выключенным"""
    profile = {"my_nick": ""}
    equal(filters.toggle_mention(profile, lambda: None), False, "закрыли окно")
    equal(profile["mention"]["enabled"], False, "флажок")
    equal(profile["my_nick"], "", "ник")
    equal(filters.toggle_mention(profile, lambda: "   "), False, "пустой ответ")
    equal(filters.toggle_mention(profile, lambda: " n1kirey "), True, "ввели ник")
    equal(profile["my_nick"], "n1kirey", "ник сохранён")
    asked = []
    equal(filters.toggle_mention(profile, lambda: asked.append(1)), False, "выключить")
    equal(filters.toggle_mention(profile, lambda: asked.append(1)), True, "включить снова")
    equal(asked, [], "ник есть — не спрашиваем")


def test_mention_in_core():
    """Подсветка в ядре: сообщение с ником получает пометку, остальные — нет"""
    use_fake_translator(FakeTranslator())
    profile = {"name": "War Thunder", "my_language": "ru", "my_nick": "n1kirey",
               "mention": {"enabled": True, "words": []}}
    c = core.Core(profile)
    assert c.process(message("Ann", "n1kirey cover me"))["mention"], "нет подсветки"
    assert not c.process(message("Ann", "cover me"))["mention"], "лишняя подсветка"


# ---------- чёрный список ----------

def test_blacklist():
    """Чёрный список: «скрывать» прячет без перевода, «не переводить» показывает оригинал"""
    fake = FakeTranslator()
    use_fake_translator(fake)
    profile = {"name": "War Thunder", "my_language": "ru", "blacklist": [
        {"kind": "nick", "value": "Spammer", "action": "hide"},
        {"kind": "phrase", "value": "free gold", "action": "raw"},
        {"kind": "nick", "value": "Bot", "action": "raw"}]}
    c = core.Core(profile)
    hidden = c.process(message("spammer", "buy now"))
    assert hidden["hidden"], "сообщение не скрыто"
    raw = c.process(message("Ann", "Get FREE GOLD here"))
    assert not raw["hidden"] and raw["translation"] is None, "фраза: должен быть оригинал"
    raw = c.process(message("Bot", "hello"))
    assert raw["translation"] is None, "ник «не переводить»: должен быть оригинал"
    equal(fake.calls, [], "переводчик не должен вызываться")
    normal = c.process(message("Ann", "hello"))
    assert not normal.get("hidden") and normal["translation"], "обычное сообщение"
    equal(filters.blacklist_action(message("Spammerx", "hi"), profile["blacklist"]), None,
          "ник сравнивается целиком")


def test_blacklist_add_rule():
    """Чёрный список: одинаковая запись не дублируется, новое действие заменяет старое"""
    profile = {}
    filters.add_rule(profile, {"kind": "nick", "value": "Bot", "action": "raw"})
    filters.add_rule(profile, {"kind": "nick", "value": "bot", "action": "hide"})
    equal(profile["blacklist"], [{"kind": "nick", "value": "bot", "action": "hide"}], "список")
