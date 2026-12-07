"""v1.0.0: первая публичная версия (номер, подзаголовок, «О программе», ограничения, настройки b0.9)"""

import http.server
import json
import os
import shutil
import tempfile
import threading

import paths
import ui
from helpers import SOURCES, equal


def test_version_number():
    """Версия v1.0.0: заголовок окна «Squadlingo v1.0.0 — игра», zip Squadlingo-v1.0.0-full/lite.zip"""
    import release
    equal(paths.VERSION, "v1.0.0", "версия")
    equal(paths.APP_SUBTITLE, "Game Chat Translator", "подзаголовок")
    equal(release.zip_name("full"), "Squadlingo-v1.0.0-full.zip", "полный zip")
    equal(release.zip_name("lite"), "Squadlingo-v1.0.0-lite.zip", "лёгкий zip")
    with open(os.path.join(SOURCES, "main.py"), encoding="utf-8") as file:
        assert 'set_title(f"{paths.APP_NAME} {paths.VERSION} — {' in file.read(), "заголовок окна"


def test_v100_is_newer_than_betas():
    """v1.0.0 новее b0.9, b0.10 и rc1; v1.0.0 = v1.0 = 1.0; v1.0.1 и v1.1.0 новее v1.0.0"""
    import updates
    for older in ("b0.9", "b0.10", "rc1", "rc2", "a0.1"):
        assert updates.is_newer("v1.0.0", older), f"v1.0.0 должна быть новее {older}"
        assert not updates.is_newer(older, "v1.0.0"), f"{older} не новее v1.0.0"
    for same in ("v1.0", "1.0", "1.0.0", "V1.0.0"):
        assert not updates.is_newer(same, "v1.0.0") and not updates.is_newer("v1.0.0", same), same
    for newer in ("v1.0.1", "v1.1.0", "v2.0.0"):
        assert updates.is_newer(newer, "v1.0.0"), f"{newer} новее v1.0.0"


class FakeReleases(http.server.BaseHTTPRequestHandler):
    tag = "v1.0.0"

    def do_GET(self):
        body = json.dumps({"tag_name": FakeReleases.tag,
                           "html_url": f"https://github.com/{paths.REPO}/releases/tag/{FakeReleases.tag}"})
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *args):
        pass


def test_no_update_to_older_beta():
    """С v1.0.0 проверка обновлений не предлагает b0.9 или rc1, а v1.0.1 предлагает"""
    import updates
    server = http.server.HTTPServer(("127.0.0.1", 0), FakeReleases)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/releases/latest"
    try:
        for tag in ("b0.9", "rc1", "v1.0.0", "v1.0"):
            FakeReleases.tag = tag
            equal(updates.check("v1.0.0", url=url), None, f"на GitHub {tag}")
        FakeReleases.tag = "v1.0.1"
        equal(updates.check("v1.0.0", url=url)["version"], "v1.0.1", "новая версия")
        equal(updates.check(url=url)["version"], "v1.0.1", "текущая версия по умолчанию — paths.VERSION")
    finally:
        server.shutdown()
        server.server_close()


def test_about_window_text():
    """«О программе» на всех языках: название, подзаголовок, версия, сборка, GitHub; пункт есть в меню"""
    import main
    try:
        for code in ("ru", "en", "es", "zh", "ja"):
            ui.set_language(code)
            text = main.about_text()
            for part in (paths.APP_NAME, paths.APP_SUBTITLE, paths.VERSION, f"github.com/{paths.REPO}", "MIT"):
                assert part in text, f"{code}: нет «{part}» в «О программе»"
            assert "{" not in text, f"{code}: не подставлено: {text}"
            assert ui.t("main.about") != "main.about", f"{code}: нет пункта меню"
    finally:
        ui.set_language("ru")
    with open(os.path.join(SOURCES, "main.py"), encoding="utf-8") as file:
        assert '(t("main.about"), self.show_about)' in file.read(), "пункт «О программе» не в меню"


def test_about_window_builds():
    """Окно «О программе» строится (скрыто) и закрывается без ошибок"""
    import tkinter as tk
    import dialogs
    import main
    import titlebar
    shown = {}
    saved = dialogs.ask_choice, titlebar.CUSTOM
    try:
        titlebar.CUSTOM = False
        root = tk.Tk()
        root.withdraw()

        def fake_choice(title, text, choices, parent):
            shown.update(title=title, text=text, keys=[key for key, _ in choices])
            return "ok"
        dialogs.ask_choice = fake_choice
        app = main.App.__new__(main.App)
        app.window = type("W", (), {"root": root})()
        app.show_about()
        root.destroy()
    finally:
        dialogs.ask_choice, titlebar.CUSTOM = saved
    equal(shown["keys"], ["github", "ok"], "кнопки")
    assert paths.VERSION in shown["text"], shown


def test_readme_title_and_limits():
    """README: первая строка — ссылка на другой язык, затем «# Squadlingo — Game Chat Translator», раздел ограничений (230, SmartScreen, SHA256, брандмауэр)"""
    checks = {
        "README.md": ["## Known limitations", "230", "SmartScreen", "antivirus", "Get-FileHash", "SHA256SUMS.txt",
                         "Phone and Windows Firewall"],
        "README.ru.md": ["## Известные ограничения", "230", "SmartScreen", "антивирус", "Get-FileHash",
                      "SHA256SUMS.txt", "Телефон и брандмауэр Windows"],
    }
    for name, words in checks.items():
        with open(os.path.join(SOURCES, name), encoding="utf-8") as file:
            text = file.read()
        other = {"README.md": "README.ru.md", "README.ru.md": "README.md"}[name]
        assert f"]({other})" in text.splitlines()[0], f"{name}: в первой строке нет ссылки на {other}"
        assert f"# {paths.APP_NAME} — {paths.APP_SUBTITLE}" in text.splitlines()[:4], f"{name}: заголовок"
        for word in words:
            assert word in text, f"{name}: нет «{word}»"
        limits = text.split("## Known limitations" if name == "README.md" else "## Известные ограничения")[1]
        assert "230" in limits.split("\n## ")[0], f"{name}: ограничение длины не в разделе ограничений"


def test_changelog_v100():
    """CHANGELOG: v1.0.0 — первая публичная версия, сразу за ней b0.9 как предыдущая"""
    with open(os.path.join(SOURCES, "CHANGELOG.md"), encoding="utf-8") as file:
        heads = [line for line in file.read().splitlines() if line.startswith("## ")]
    assert heads[0].startswith("## v1.0.0") and "публичная" in heads[0], heads[0]
    assert heads[1].startswith("## b0.9"), heads[1]


def test_b09_settings_still_work():
    """Настройки b0.9 из %APPDATA%\\Squadlingo подхватываются без изменений: settings.json, профили, сленг"""
    import main
    names = ("APPDATA", "DATA", "PROFILES", "LOGS", "RESULTS", "SETTINGS", "BACKUP_B04")
    saved = {name: getattr(paths, name) for name in names}
    folder = tempfile.mkdtemp(prefix="app_tests_v100_")
    try:
        paths.APPDATA = folder                            # настоящий %APPDATA% не трогаем
        paths.DATA = os.path.join(folder, paths.APP_NAME)
        paths.PROFILES = os.path.join(paths.DATA, "profiles")
        paths.LOGS = os.path.join(paths.DATA, "logs")
        paths.RESULTS = os.path.join(paths.DATA, "results")
        paths.SETTINGS = os.path.join(paths.DATA, "settings.json")
        paths.BACKUP_B04 = os.path.join(paths.DATA, "backup_b0.4")
        paths.prepare()                                   # так папку создала b0.9
        b09 = {"game": "Helldivers 2", "ui_language": "es", "check_updates": False, "system_title": True,
               "demo_hint_shown": True, "phone_firewall_hint_shown": True,
               "common_slang_added": ["dc", "ds", "mic", "vc"], "auto_game": False}
        with open(paths.SETTINGS, "w", encoding="utf-8") as file:
            json.dump(b09, file, ensure_ascii=False, indent=4)
        profile = os.path.join(paths.PROFILES, "war_thunder.json")
        with open(profile, encoding="utf-8") as file:
            data = json.load(file)
        data["my_nick"] = "Tester"
        with open(profile, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
        before = {name: open(os.path.join(paths.PROFILES, name), "rb").read()
                  for name in os.listdir(paths.PROFILES)}
        settings_before = open(paths.SETTINGS, "rb").read()

        paths.prepare()                                   # запуск v1.0.0
        equal(open(paths.SETTINGS, "rb").read(), settings_before, "settings.json не изменился")
        equal(main.load_settings(), b09, "настройки читаются")
        equal(ui.initial_language(main.load_settings()), "es", "язык интерфейса из настроек")
        after = {name: open(os.path.join(paths.PROFILES, name), "rb").read() for name in os.listdir(paths.PROFILES)}
        equal(after, before, "профили, фразы и сленг не тронуты")
        equal(main.load_profile(profile)["my_nick"], "Tester", "свой ник в профиле")
    finally:
        for name, value in saved.items():
            setattr(paths, name, value)
        ui.set_language("ru")
        shutil.rmtree(folder, ignore_errors=True)


def test_repository_files():
    """.gitattributes: bat-файлы с CRLF; снимки окон (screens_ui.py) находят код программы до helpers"""
    with open(os.path.join(SOURCES, ".gitattributes"), encoding="utf-8") as file:
        rules = file.read()
    assert "*.bat text eol=crlf" in rules, ".gitattributes без правила для bat"
    with open(os.path.join(SOURCES, "tests", "screens_ui.py"), encoding="utf-8") as file:
        code = file.read()
    assert "import helpers" not in code.split("import paths")[0], "screens_ui.py: helpers до пути к коду программы"
    with open(os.path.join(SOURCES, "RELEASE_CONTENTS.md"), encoding="utf-8") as file:
        assert ".gitattributes" in file.read(), "RELEASE_CONTENTS.md не знает про .gitattributes"


def test_first_start_language_from_windows():
    """Первый запуск: язык интерфейса = язык Windows (ru/en/es/zh/ja), любой другой — английский"""
    import types
    saved = ui.ctypes
    cases = {0x0419: "ru", 0x0409: "en", 0x0809: "en", 0x0C0A: "es", 0x080A: "es", 0x0804: "zh", 0x0404: "zh",
             0x0411: "ja", 0x0407: "en", 0x0422: "en", 0x040C: "en", 0x0415: "en", 0x0412: "en", 0x0000: "en"}
    try:
        for langid, expected in cases.items():
            kernel = types.SimpleNamespace(GetUserDefaultUILanguage=lambda value=langid: value)
            ui.ctypes = types.SimpleNamespace(windll=types.SimpleNamespace(kernel32=kernel))
            equal(ui.initial_language({}), expected, f"Windows LANGID {langid:#06x}")

        def broken():
            raise OSError("нет kernel32")
        ui.ctypes = types.SimpleNamespace(windll=types.SimpleNamespace(
            kernel32=types.SimpleNamespace(GetUserDefaultUILanguage=broken)))
        equal(ui.initial_language({}), "en", "язык Windows не узнать")
    finally:
        ui.ctypes = saved
    # Первый запуск остаётся первым: подготовка папки настроек не создаёт settings.json.
    names = ("APPDATA", "DATA", "PROFILES", "LOGS", "RESULTS", "SETTINGS", "BACKUP_B04")
    saved_paths = {name: getattr(paths, name) for name in names}
    folder = tempfile.mkdtemp(prefix="app_tests_first_")
    try:
        paths.APPDATA = folder                            # настоящий %APPDATA% не трогаем
        paths.DATA = os.path.join(folder, paths.APP_NAME)
        paths.PROFILES = os.path.join(paths.DATA, "profiles")
        paths.LOGS = os.path.join(paths.DATA, "logs")
        paths.RESULTS = os.path.join(paths.DATA, "results")
        paths.SETTINGS = os.path.join(paths.DATA, "settings.json")
        paths.BACKUP_B04 = os.path.join(paths.DATA, "backup_b0.4")
        paths.prepare()
        assert not os.path.exists(paths.SETTINGS), "settings.json появился до выбора языка"
        import main
        equal(main.load_settings(), {}, "настроек при первом запуске нет")
    finally:
        for name, value in saved_paths.items():
            setattr(paths, name, value)
        shutil.rmtree(folder, ignore_errors=True)
