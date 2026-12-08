"""b0.9: релиз-кандидат (название, лицензии, отчёт об ошибке, обновления, сборки, чистка)"""

import hashlib
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import zipfile

import paths
import ui
from helpers import SOURCES, Skip, equal

VERSION_DIR = os.path.dirname(SOURCES)          # папка версии: сборки и release рядом с исходниками


# ---------- название в одном месте ----------

def test_app_name_in_one_place():
    """Название и адрес — в paths.APP_NAME и paths.REPO; папка настроек и надписи берут их оттуда"""
    equal(paths.APP_NAME, "Squadlingo", "название")
    equal(paths.REPO, "n1kirey/squadlingo", "адрес на GitHub")
    equal(os.path.basename(os.path.join(paths.APPDATA, paths.APP_NAME)), "Squadlingo", "папка настроек")
    equal(paths.LOG_NAME, "squadlingo.log", "журнал")
    with open(os.path.join(SOURCES, "paths.py"), encoding="utf-8") as file:
        text = file.read()
    assert 'DATA = os.path.join(APPDATA, APP_NAME)' in text, "папка настроек не из APP_NAME"
    with open(os.path.join(SOURCES, "app.spec"), encoding="utf-8") as file:
        spec = file.read()
    assert "name=paths.APP_NAME" in spec and "paths.APP_NAME" in spec, "имя exe не из APP_NAME"
    assert 'StringStruct("ProductName", paths.APP_NAME)' in spec, "ProductName exe не из APP_NAME"
    assert 'StringStruct("FileDescription", f"{paths.APP_NAME} — {paths.APP_SUBTITLE}")' in spec,         "FileDescription exe не из APP_NAME и APP_SUBTITLE"
    with open(os.path.join(SOURCES, "main.py"), encoding="utf-8") as file:
        main_text = file.read()
    assert 'set_title(f"{paths.APP_NAME}' in main_text, "заголовок окна не из APP_NAME"
    # Надписи с {app} подставляют название сами — и после переименования.
    old = paths.APP_NAME
    try:
        paths.APP_NAME = "NewName"
        for code in ("en", "ru", "ja"):
            ui.set_language(code)
            text = ui.t("main.profile_file")
            assert "NewName" in text and "{app}" not in text and "Squadlingo" not in text, f"{code}: {text}"
    finally:
        paths.APP_NAME = old
        ui.set_language("ru")


def test_no_hardcoded_name_in_strings():
    """В файлах языков нет названия (ни старого, ни нового) напрямую — только {app}"""
    for name in os.listdir(os.path.join(SOURCES, "lang")):
        with open(os.path.join(SOURCES, "lang", name), encoding="utf-8") as file:
            for key, text in json.load(file).items():
                for word in (paths.APP_NAME, paths.FIRST_NAME):
                    assert word.lower() not in text.lower(), f"{name}: «{key}» пишет название напрямую: {text}"


def test_readme_uses_app_name():
    """README называют программу так же, как APP_NAME (напоминание при переименовании)"""
    for name in ("README.md", "README.ru.md"):
        with open(os.path.join(SOURCES, name), encoding="utf-8") as file:
            text = file.read()
        assert f"{chr(10)}# {paths.APP_NAME} " in text[:200], f"{name}: заголовок не с {paths.APP_NAME}"
        assert f"%APPDATA%\\{paths.APP_NAME}" in text, f"{name}: папка настроек не %APPDATA%\\{paths.APP_NAME}"
        assert f"github.com/{paths.REPO}" in text, f"{name}: нет ссылки на github.com/{paths.REPO}"


def test_migrate_old_settings_folder():
    """Переименование: старая папка настроек копируется в новую, старая остаётся, ключи работают"""
    import keystore
    appdata = tempfile.mkdtemp(prefix="app_tests_rename_")
    old_data = os.path.join(appdata, paths.FIRST_NAME)          # первое название
    new_data = os.path.join(appdata, paths.APP_NAME)            # %APPDATA%\Squadlingo
    saved = paths.DATA
    try:
        os.makedirs(os.path.join(old_data, "profiles"))
        with open(os.path.join(old_data, "profiles", "war_thunder.json"), "w", encoding="utf-8") as file:
            json.dump({"name": "War Thunder", "my_nick": "Tester"}, file)
        paths.DATA = old_data
        keystore.put("deepl", "secret-key-123:fx")
        equal(paths.migrate_old_data(appdata, new_data), old_data, "скопировано из старой папки")
        assert os.path.exists(os.path.join(new_data, "profiles", "war_thunder.json")), "профиль не скопирован"
        assert os.path.exists(os.path.join(old_data, "keys.json")), "старая папка должна остаться"
        paths.DATA = new_data
        equal(keystore.get("deepl"), "secret-key-123:fx", "ключ расшифровывается в новой папке")
        # Второй запуск: новая папка уже есть — ничего не копируем и не перезаписываем.
        equal(paths.migrate_old_data(appdata, new_data), None, "второй раз")
        # То же имя (не переименовывали) — ничего не делаем.
        equal(paths.migrate_old_data(appdata, os.path.join(appdata, "Other")), old_data, "любое новое имя")
        equal(paths.migrate_old_data(appdata, old_data), None, "имя не менялось")
    finally:
        paths.DATA = saved
        shutil.rmtree(appdata, ignore_errors=True)


def test_keystore_entropy_unchanged():
    """«Соль» шифрования ключей не зависит от названия (иначе старые ключи не расшифруются)"""
    import keystore
    import hashlib
    equal(hashlib.sha256(keystore.ENTROPY).hexdigest(),
          "be2bee5a2f415e121da31918f2e44dc41a831d1587d41ddbd27f096599162e22", "соль DPAPI (как в b0.4–b0.9)")
    with open(os.path.join(SOURCES, "keystore.py"), encoding="utf-8") as file:
        assert "paths.APP_NAME + \" chat" not in file.read(), "соль не должна зависеть от APP_NAME"


# ---------- сообщить об ошибке ----------

def test_bug_report_is_clean():
    """Отчёт об ошибке: версия и Windows есть; ключей, текстов чата и имени пользователя нет"""
    import bugreport
    user = os.path.basename(os.path.expanduser("~")) or "someone"
    log = os.path.join(paths.DATA, "report_test.log")
    with open(log, "w", encoding="utf-8") as file:
        file.write("\n".join([
            f"=== 2026-12-07 запуск {paths.APP_NAME} {paths.VERSION}",
            "Перевод: ошибка для «привет, это мой секретный текст»",
            "message {'nick': 'SecretNick', 'text': 'my private words'}",
            f'  File "C:\\Users\\{user}\\AppData\\Local\\{paths.APP_NAME}\\main.py", line 12, in run',
            f"open C:\\Users\\{user}\\AppData\\Roaming\\{paths.APP_NAME}\\logs failed",
            "DeepL: Authorization: DeepL-Auth-Key my-real-key-000:fx",
            "openai: Bearer sk-ABCDEFGHIJKLMNOPQRSTUVWX123456",
            "api_key=abcdef1234567890abcdef12 rejected",
            "ключ my-stored-key-42 не подошёл",
        ]))
    report = bugreport.build(game="War Thunder", source_type="war_thunder_localhost", log_path=log,
                             keys=["my-stored-key-42"])
    for bad in ("привет", "секретный", "SecretNick", "private words", user, "my-real-key", "sk-ABCDEFG",
                "abcdef1234567890", "my-stored-key-42"):
        assert bad not in report, f"в отчёт попало «{bad}»"
    for good in (paths.APP_NAME, paths.VERSION, "Windows", "War Thunder", "main.py", "line 12"):
        assert good in report, f"в отчёте нет «{good}»"
    url = bugreport.issue_url()
    assert url.startswith(f"https://github.com/{paths.REPO}/issues/new?"), url
    assert user not in url and "body" not in url, "в адресе только заголовок, без отчёта и личного"


CHAT_LINES = [
    # (строка журнала, что не должно попасть в отчёт)
    ("[14] xiaolong88: 小心左边有坦克", ["xiaolong88", "小心", "坦克"]),
    ("[15] Vasya_Pupkin: прикройте меня на точке Б", ["Vasya_Pupkin", "прикройте", "точке"]),
    ("[12:34] SniperWolf: enemy tank behind the church", ["SniperWolf", "enemy tank", "church"]),
    ("[12:34:56] 山田太郎: 右側に敵がいます", ["山田太郎", "右側", "敵がいます"]),
    ("[All] [12:35] tanker_77: gg wp", ["tanker_77", "gg wp"]),
    ("[Команда] Медведь: «держим фланг»", ["Медведь", "держим"]),
    ("Иван: где вы все", ["Иван", "где вы все"]),
    ("Kenji: 'nice shot'", ["Kenji", "nice shot"]),
    ('noob123: "help me pls"', ["noob123", "help me"]),
    ("小龙：你好朋友", ["小龙", "你好"]),
    ("さくら: こんにちは、みなさん", ["さくら", "こんにちは"]),
]


def test_bug_report_removes_chat_lines():
    """Строки чата («[14] ник: текст», «[12:34] ник: текст», «ник: текст») убираются целиком на всех языках"""
    import bugreport
    log = os.path.join(paths.DATA, "report_chat.log")
    service = [
        f"=== 2026-12-07 15:00:00 запуск {paths.APP_NAME} {paths.VERSION}",
        "Имитатор War Thunder запущен: 127.0.0.1:8111",
        "Traceback (most recent call last):",
        '  File "C:\\Programs\\App\\_internal\\source_screen.py", line 210, in read',
        "ValueError: could not convert string to float",
        "urllib.error.URLError: <urlopen error timed out>",
        "DeepL: HTTP 403, проверьте ключ",
        "Автовыбор игры: War Thunder",
    ]
    with open(log, "w", encoding="utf-8") as file:
        file.write("\n".join(service + [line for line, _ in CHAT_LINES]))
    report = bugreport.build(log_path=log, keys=[])
    for line, secrets in CHAT_LINES:
        for secret in secrets:
            assert secret not in report, f"в отчёт попало «{secret}» из строки {line}"
    equal(report.count(bugreport.CHAT_REMOVED), len(CHAT_LINES), "убранных строк чата")
    for kept in ("Traceback", "source_screen.py", "line 210", "ValueError: could not convert",
                 "URLError", "DeepL: HTTP 403", "Автовыбор игры", "Имитатор War Thunder запущен"):
        assert kept in report, f"служебная строка пропала: {kept}"


def test_fake_war_thunder_prints_no_chat():
    """Имитатор War Thunder не печатает тексты сообщений (только запуск и остановку)"""
    with open(os.path.join(SOURCES, "fake_war_thunder.py"), encoding="utf-8") as file:
        text = file.read()
    prints = re.findall(r"print\((.*)\)", text)
    assert prints, "нет сообщений о запуске"
    for line in prints:
        assert "nick" not in line and "text" not in line and "msg" not in line, f"печатает чат: {line}"


def test_bug_report_only_last_run():
    """В отчёт идут строки только с последнего запуска этой версии, не больше 60"""
    import bugreport
    log = os.path.join(paths.DATA, "report_runs.log")
    with open(log, "w", encoding="utf-8") as file:
        file.write("\n".join([
            f"=== 2026-12-05 10:00:00 запуск {paths.APP_NAME} b0.6", "строка из b0.6",
            f"=== 2026-12-06 10:00:00 запуск {paths.APP_NAME} b0.8", "строка из b0.8",
            f"=== 2026-12-07 10:00:00 запуск {paths.APP_NAME} {paths.VERSION}", "строка из этой версии",
        ]))
    lines = bugreport.last_log_lines(log)
    equal(lines, [f"=== 2026-12-07 10:00:00 запуск {paths.APP_NAME} {paths.VERSION}", "строка из этой версии"],
          "только последний запуск")
    report = bugreport.build(log_path=log, keys=[])
    assert "b0.6" not in report and "b0.8" not in report and "строка из этой версии" in report, report
    # Длинный последний запуск — всё равно не больше 60 строк.
    with open(log, "a", encoding="utf-8") as file:
        file.write("\n" + "\n".join(f"шаг {n}" for n in range(100)))
    lines = bugreport.last_log_lines(log)
    equal(len(lines), 60, "строк")
    equal(lines[-1], "шаг 99", "последняя строка")
    # Запуска этой версии нет — последние 60 строк.
    with open(log, "w", encoding="utf-8") as file:
        file.write("\n".join([f"=== 2026-12-05 10:00:00 запуск {paths.APP_NAME} b0.6"] + [f"старое {n}" for n in range(80)]))
    lines = bugreport.last_log_lines(log)
    equal((len(lines), lines[0], lines[-1]), (60, "старое 20", "старое 79"), "без запуска этой версии")


def test_bug_report_without_log():
    """Нет журнала — отчёт всё равно собирается"""
    import bugreport
    report = bugreport.build(log_path=os.path.join(paths.DATA, "нет_такого.log"), keys=[])
    assert "(empty)" in report and paths.VERSION in report, report


# ---------- проверка обновлений ----------

def test_version_order():
    """Номера версий сравниваются правильно: b0.9 < b0.10 < rc1 < v1.0 < v1.0.1"""
    import updates
    order = ["a0.9", "b0.1", "b0.9", "b0.10", "rc1", "v1.0", "1.0.1", "v1.1", "v2"]
    for older, newer in zip(order, order[1:]):
        assert updates.is_newer(newer, older), f"{newer} должна быть новее {older}"
        assert not updates.is_newer(older, newer), f"{older} не новее {newer}"
    assert not updates.is_newer("v1.0", "v1.0.0"), "1.0 и 1.0.0 — одна версия"
    assert not updates.is_newer("latest", "b0.9"), "непонятный номер — не новее"


class FakeGitHub(http.server.BaseHTTPRequestHandler):
    """Подставной GitHub на этом компьютере: ответ задаётся в FakeGitHub.answer."""
    answer = b"{}"
    calls = 0

    def do_GET(self):
        FakeGitHub.calls += 1
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(FakeGitHub.answer)

    def log_message(self, *args):
        pass


def test_update_check():
    """Проверка обновлений: новее — ссылка на страницу; та же, старее, мусор, нет сети — ничего"""
    import updates
    server = http.server.HTTPServer(("127.0.0.1", 0), FakeGitHub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/releases/latest"
    try:
        page = f"https://github.com/{paths.REPO}/releases/tag/v1.0"
        FakeGitHub.answer = json.dumps({"tag_name": "v1.0", "html_url": page}).encode()
        equal(updates.check("b0.9", url=url), {"version": "v1.0", "url": page}, "новая версия")
        FakeGitHub.answer = json.dumps({"tag_name": "b0.9", "html_url": page}).encode()
        equal(updates.check("b0.9", url=url), None, "та же версия")
        FakeGitHub.answer = json.dumps({"tag_name": "b0.8"}).encode()
        equal(updates.check("b0.9", url=url), None, "старее")
        FakeGitHub.answer = json.dumps({"tag_name": "v9", "html_url": "https://evil.example/x"}).encode()
        equal(updates.check("b0.9", url=url)["url"], f"https://github.com/{paths.REPO}/releases",
              "чужая ссылка заменяется страницей релизов")
        FakeGitHub.answer = b"<html>not json"
        equal(updates.check("b0.9", url=url), None, "мусор вместо JSON")
    finally:
        server.shutdown()
        server.server_close()
    equal(updates.check("b0.9", url=url, timeout=1), None, "сервер не отвечает")
    assert updates.latest_url() == f"https://api.github.com/repos/{paths.REPO}/releases/latest"


def test_update_check_can_be_disabled():
    """Отключённая проверка не делает ни одного запроса; по умолчанию включена"""
    import main
    import updates
    equal(updates.enabled({}), True, "по умолчанию")
    equal(updates.enabled({"check_updates": False}), False, "отключено")
    calls = []
    saved_check, saved_settings, saved_state = updates.check, main.load_settings, dict(main.UPDATE)
    try:
        updates.check = lambda *a, **k: calls.append(1)
        main.load_settings = lambda: {"check_updates": False}
        main.UPDATE.update(checked=False, found=None)
        app = main.App.__new__(main.App)
        app.start_update_check()
        equal(calls, [], "запросов при отключённой проверке")
        equal(main.UPDATE["checked"], False, "проверка не начиналась")
    finally:
        updates.check, main.load_settings = saved_check, saved_settings
        main.UPDATE.clear()
        main.UPDATE.update(saved_state)


# ---------- сборки и zip ----------

def make_fake_build(dist, flavor, extra=()):
    import release
    root = os.path.join(dist, release.folder_name(flavor))
    os.makedirs(os.path.join(root, "_internal", "lang"))
    for name in [f"{paths.APP_NAME}.exe", "_internal/lang/ui_en.json", "_internal/build.json", *extra]:
        path = os.path.join(root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as file:
            file.write(name)


def test_zip_and_checksums():
    """zip для игроков: программа и документы, без служебного; SHA256SUMS.txt верный"""
    import release
    dist = tempfile.mkdtemp(prefix="app_tests_dist_")
    out = os.path.join(dist, "release")
    try:
        make_fake_build(dist, "full")
        target = release.make_zip("full", dist=dist, out=out, docs_folder=SOURCES)
        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
        root = release.folder_name("full")
        for needed in (f"{root}/{paths.APP_NAME}.exe", f"{root}/README.md", f"{root}/README.ru.md",
                       f"{root}/LICENSE", f"{root}/THIRD_PARTY_LICENSES.md", f"{root}/CHANGELOG.md"):
            assert needed in names, f"в zip нет {needed}"
        equal(os.path.basename(target), f"{paths.APP_NAME}-{paths.VERSION}-full.zip", "имя zip")
        sums = release.write_sums([target], out=out)
        with open(sums, encoding="utf-8") as file:
            line = file.read().strip()
        with open(target, "rb") as file:
            digest = hashlib.sha256(file.read()).hexdigest()
        equal(line, f"{digest} *{os.path.basename(target)}", "строка SHA256SUMS.txt")
        # Служебное в сборке — zip не делается.
        make_fake_build(dist, "lite", extra=["tests/test_x.py"])
        try:
            release.make_zip("lite", dist=dist, out=out, docs_folder=SOURCES)
        except RuntimeError as error:
            assert "tests/" in str(error), error
        else:
            raise AssertionError("zip со служебным файлом не должен собираться")
    finally:
        shutil.rmtree(dist, ignore_errors=True)


def test_forbidden_files_rule():
    """Правило «служебное в zip нельзя»: тесты, bat, CLAUDE.md, наши .py, инструменты, ключи"""
    import release
    for bad in ("App/tests/run_all.py", "App/check.bat", "App/build.bat", "App/RELEASE_CONTENTS.md", "App/CLAUDE.md", "App/main.py",
                "App/_internal/compare_ocr.pyc", "App/keys.json", "App/_internal/__pycache__/x.pyc"):
        assert release.forbidden(bad), f"должно быть запрещено: {bad}"
    for good in ("App/App.exe", "App/_internal/lang/ui_en.json", "App/README.md", "App/LICENSE",
                 "App/_internal/somelib/__init__.py", "App/_internal/PIL/_imaging.cp314-win_amd64.pyd"):
        assert not release.forbidden(good), f"должно быть можно: {good}"


def test_built_zips():
    """Собранные zip в папке release: без служебного, суммы совпадают (если выпуск уже собран)"""
    import release
    out = os.path.join(VERSION_DIR, "release")
    sums = os.path.join(out, "SHA256SUMS.txt")
    if not os.path.exists(sums):
        raise Skip("выпуск ещё не собран (pack.bat)")
    with open(sums, encoding="utf-8") as file:
        lines = [line.split(" *") for line in file.read().splitlines() if line.strip()]
    equal(sorted(name for _, name in lines), sorted(release.zip_name(f) for f in release.FLAVORS), "zip в списке")
    for digest, name in lines:
        equal(release.sha256(os.path.join(out, name)), digest, f"сумма {name}")
        with zipfile.ZipFile(os.path.join(out, name)) as archive:
            bad = [n for n in archive.namelist() if release.forbidden(n)]
        assert not bad, f"{name}: служебное в zip: {bad[:5]}"


def test_lite_build_has_no_ocr():
    """Лёгкая сборка: нет RapidOCR, onnxruntime, numpy, opencv; источник «экран» честно об этом пишет"""
    import ocr_engines
    lite = os.path.join(VERSION_DIR, f"{paths.APP_NAME}-lite", "_internal")
    if os.path.isdir(lite):
        names = {name.lower() for name in os.listdir(lite)}
        for heavy in ("rapidocr", "onnxruntime", "numpy", "cv2"):
            assert not any(name.startswith(heavy) for name in names), f"в лёгкой сборке есть {heavy}"
        with open(os.path.join(lite, "build.json"), encoding="utf-8") as file:
            equal(json.load(file)["flavor"], "lite", "пометка сборки")
        full = os.path.join(VERSION_DIR, paths.APP_NAME, "_internal")
        if os.path.isdir(full):
            assert os.path.isdir(os.path.join(full, "rapidocr")), "в полной сборке нет rapidocr"
    saved = paths.flavor
    try:
        paths.flavor = lambda: "lite"
        engine = ocr_engines.RapidOcrEngine("cyrillic")
        try:
            engine.load()
        except ocr_engines.EngineMissing as error:
            assert paths.APP_NAME in str(error), str(error)
        else:
            raise AssertionError("в лёгкой сборке распознавание не должно запускаться")
    finally:
        paths.flavor = saved


def test_no_developer_tools_in_built_program():
    """В собранной программе меню «Инструменты» нет даже с "developer": true; в spec инструменты исключены"""
    import main
    saved_settings = main.load_settings
    had_frozen = hasattr(sys, "frozen")
    try:
        main.load_settings = lambda: {"developer": True}
        equal(main.developer_mode(), True, "из исходников с developer")
        sys.frozen = True
        equal(main.developer_mode(), False, "в собранной программе")
    finally:
        main.load_settings = saved_settings
        if not had_frozen:
            del sys.frozen
    with open(os.path.join(SOURCES, "app.spec"), encoding="utf-8") as file:
        spec = file.read()
    for name in ("compare_ocr", "compare_translators", "bidi"):
        assert f'"{name}"' in spec.split("excludes = [")[1].split("]")[0], f"{name} не исключён из сборки"
    assert "windows_ocr.ps1" not in spec, "windows_ocr.ps1 не нужен в сборке"


# ---------- лицензии ----------

def test_licenses():
    """LICENSE — MIT (n1kirey); THIRD_PARTY_LICENSES.md перечисляет зависимости и нет LGPL python-bidi"""
    with open(os.path.join(SOURCES, "LICENSE"), encoding="utf-8") as file:
        text = file.read()
    assert text.startswith("MIT License") and "Copyright (c) 2026 n1kirey" in text, "LICENSE"
    with open(os.path.join(SOURCES, "THIRD_PARTY_LICENSES.md"), encoding="utf-8") as file:
        third = file.read()
    for name in ("rapidocr", "onnxruntime", "pillow", "mss", "segno", "numpy", "opencv", "Python",
                 "Tcl/Tk", "PyInstaller bootloader", "PaddleOCR"):
        assert name.lower() in third.lower(), f"в THIRD_PARTY_LICENSES.md нет {name}"
    assert "python-bidi" not in third, "python-bidi (LGPL) не должен входить в сборку"
    assert "## License texts" in third, "нет текстов лицензий"


# ---------- чистка ----------

def repository_files():
    skip_dirs = {"__pycache__", "screens_ui", ".git"}
    for folder, dirs, names in os.walk(SOURCES):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for name in names:
            if name.endswith((".py", ".md", ".bat", ".spec", ".json", ".txt", ".ps1")) or name == ".gitignore":
                yield os.path.join(folder, name)


def test_no_local_paths():
    """В коде и документах нет локальных путей и рабочих папок разработки"""
    # Слова собраны по частям, чтобы этот файл сам не нашёлся.
    marks = ["План" + "\\", "План" + "/", "папк" + "е План", "Al" + "fa\\", "Al" + "fa/", "Al" + "fa\\\\",
             "D:" + "\\", "D:" + "/", "C:\\" + "Users\\" + os.path.basename(os.path.expanduser("~")),
             "CLAUDE" + ".md в"]
    user = os.path.basename(os.path.expanduser("~"))
    found = []
    for path in repository_files():
        if os.path.basename(path) in ("THIRD_PARTY_LICENSES.md",):
            continue
        with open(path, encoding="utf-8", errors="replace") as file:
            for number, line in enumerate(file, 1):
                for mark in marks:
                    if mark in line:
                        found.append(f"{os.path.relpath(path, SOURCES)}:{number}: {mark}")
                # Имя пользователя Windows этого компьютера — нигде, в любом написании пути.
                if user and len(user) >= 3 and re.search(r"(?i)users[\\/]+" + re.escape(user) + r"\b", line):
                    found.append(f"{os.path.relpath(path, SOURCES)}:{number}: имя пользователя в пути")
    assert not found, "локальные пути: " + "; ".join(found[:8])


def test_gitignore():
    """.gitignore не пускает в git сборки, zip, кэш Python, журналы и личные файлы"""
    with open(os.path.join(SOURCES, ".gitignore"), encoding="utf-8") as file:
        rules = file.read().split()
    for rule in ("Squadlingo/", "Squadlingo-*/", "release/", "*.zip", "__pycache__/", "*.pyc", "logs/", "keys.json",
                 "settings.json", "tests/screens_ui/"):
        assert rule in rules, f"в .gitignore нет {rule}"


def test_tests_in_one_place():
    """Проверки лежат в одном месте (Исходники/tests); корневой check.bat запускает их"""
    assert not os.path.isdir(os.path.join(VERSION_DIR, "tests")), "лишняя копия tests рядом с исходниками"
    bat = os.path.join(VERSION_DIR, "check.bat")
    if os.path.exists(bat):
        with open(bat, encoding="utf-8") as file:
            text = file.read()
        assert "tests\\run_all.py" in text and os.path.basename(SOURCES) in text, "check.bat не туда"


def test_readme_contents():
    """README: безопасность, античит, строка про обращение к GitHub, заметка про антивирус, скриншоты, без заглушки GIF"""
    checks = {
        "README.md": ["No injection", "clipboard", "Easy Anti-Cheat", "one request to GitHub",
                         "turn it off", "Bkav", "build.bat"],
        "README.ru.md": ["Без внедрения", "буфер обмена", "Easy Anti-Cheat", "один раз обращается к GitHub",
                      "можно отключить", "Bkav", "build.bat"],
    }
    for name, words in checks.items():
        with open(os.path.join(SOURCES, name), encoding="utf-8") as file:
            text = file.read()
        for word in words:
            assert word in text, f"{name}: нет «{word}»"
        assert "GIF" not in text, f"{name}: осталась заглушка GIF"
        for image in re.findall(r"\]\((docs/[^)]+\.png)\)", text):
            assert os.path.exists(os.path.join(SOURCES, image)), f"{name}: нет картинки {image}"


# ---------- переименование в Squadlingo ----------

def old_name_found(text):
    return paths.FIRST_NAME.lower() in text.lower()


def test_no_old_name_left():
    """Старого названия нет в коде, README, файлах языков и именах файлов (кроме миграции и записи в CHANGELOG)"""
    found = []
    for folder, dirs, names in os.walk(SOURCES):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "screens_ui", ".git")]
        for name in dirs + names:
            if old_name_found(name):
                found.append(f"имя файла: {os.path.relpath(os.path.join(folder, name), SOURCES)}")
    for path in repository_files():
        with open(path, encoding="utf-8", errors="replace") as file:
            text = file.read()
        relative = os.path.relpath(path, SOURCES)
        if relative == "CHANGELOG.md":
            # Разрешена только запись о переименовании (первый пункт b0.9).
            start = text.index("- **Новое название")
            text = text[:start] + text[text.index("\n- ", start + 1):]
        for number, line in enumerate(text.splitlines(), 1):
            if relative == "paths.py" and line.startswith("FIRST_NAME = "):
                continue                      # строка миграции старой папки
            if old_name_found(line):
                found.append(f"{relative}:{number}: {line.strip()[:80]}")
    assert not found, f"старое название осталось ({len(found)}): " + "; ".join(found[:8])


def test_built_program_has_new_name():
    """Сборки: Squadlingo\\Squadlingo.exe и Squadlingo-lite; ProductName = Squadlingo, FileDescription с подзаголовком"""
    import ctypes
    exe = os.path.join(VERSION_DIR, paths.APP_NAME, paths.APP_NAME + ".exe")
    if not os.path.exists(exe):
        raise Skip("программа ещё не собрана")
    assert os.path.exists(os.path.join(VERSION_DIR, paths.APP_NAME + "-lite", paths.APP_NAME + ".exe")), "нет lite"
    version = ctypes.windll.version
    size = version.GetFileVersionInfoSizeW(exe, None)
    data = ctypes.create_string_buffer(size)
    assert version.GetFileVersionInfoW(exe, 0, size, data), "нет свойств exe"
    for field in ("ProductName", "FileDescription", "OriginalFilename"):
        value = ctypes.c_wchar_p()
        length = ctypes.c_uint()
        ok = version.VerQueryValueW(data, f"\\StringFileInfo\\040904B0\\{field}", ctypes.byref(value),
                                    ctypes.byref(length))
        assert ok, f"нет {field}"
        expected = {"ProductName": paths.APP_NAME, "FileDescription": f"{paths.APP_NAME} — {paths.APP_SUBTITLE}",
                    "OriginalFilename": paths.APP_NAME + ".exe"}[field]
        equal(value.value, expected, field)


def test_zip_has_no_old_name():
    """В zip и их именах нет старого названия; внутри Squadlingo\\Squadlingo.exe"""
    import release
    out = os.path.join(VERSION_DIR, "release")
    if not os.path.exists(os.path.join(out, "SHA256SUMS.txt")):
        raise Skip("выпуск ещё не собран (pack.bat)")
    for name in os.listdir(out):
        assert not old_name_found(name), f"в папке выпуска старое имя: {name}"
    for flavor in release.FLAVORS:
        with zipfile.ZipFile(os.path.join(out, release.zip_name(flavor))) as archive:
            names = archive.namelist()
            bad = [n for n in names if old_name_found(n)]
            assert not bad, f"{flavor}: старое имя в zip: {bad[:5]}"
            assert f"{release.folder_name(flavor)}/{paths.APP_NAME}.exe" in names, f"{flavor}: нет exe"
            for doc in ("README.md", "README.ru.md", "LICENSE"):
                text = archive.read(f"{release.folder_name(flavor)}/{doc}").decode("utf-8")
                assert not old_name_found(text), f"{flavor}: старое имя в {doc}"


def test_old_profile_files_still_import():
    """Файл профиля прежнего формата (расширение и пометка из первого названия) открывается"""
    import profile_share
    folder = tempfile.mkdtemp(prefix="app_tests_share_")
    old_mark = paths.FIRST_NAME.lower() + "game"
    path = os.path.join(folder, "wt." + old_mark)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(old_mark + ".json", json.dumps({"format": old_mark, "version": 1}))
        with open(paths.bundled("profiles", "war_thunder.json"), encoding="utf-8") as file:
            archive.writestr("profile.json", file.read())
    package = profile_share.read_package(path, check_patterns=False)
    equal(package["profile"]["name"], "War Thunder", "профиль из старого файла")
    equal(profile_share.EXTENSION, ".squadlingo", "новое расширение")
    assert "*." + old_mark in profile_share.PATTERNS, "старое расширение в окне «Открыть»"
    shutil.rmtree(folder, ignore_errors=True)


# ---------- брандмауэр ----------

def test_firewall_hint():
    """Подсказка про брандмауэр: один раз перед первым включением телефона, на всех языках, есть в README"""
    import main
    settings = {}
    equal(main.take_firewall_hint(settings), True, "первый раз")
    equal(main.take_firewall_hint(settings), False, "второй раз")
    words = {"ru": ["Отмена", "Частная"], "en": ["Cancel", "Private"], "es": ["Cancelar", "Privada"],
             "zh": ["取消", "专用"], "ja": ["キャンセル", "プライベート"]}
    try:
        for code, needed in words.items():
            ui.set_language(code)
            text = main.firewall_hint()
            assert paths.APP_NAME in text and "{app}" not in text, f"{code}: нет названия"
            for word in needed:
                assert word in text, f"{code}: нет «{word}»"
    finally:
        ui.set_language("ru")
    for name, needed in (("README.md", ["Firewall", "Cancel", "Private"]),
                         ("README.ru.md", ["брандмауэр", "Отмена", "Частная"])):
        with open(os.path.join(SOURCES, name), encoding="utf-8") as file:
            text = file.read()
        for word in needed:
            assert word in text, f"{name}: нет «{word}»"
    with open(os.path.join(SOURCES, "main.py"), encoding="utf-8") as file:
        code = file.read()
    toggle = code[code.index("def toggle_phone"):code.index("def phone_info")]
    assert toggle.index("take_firewall_hint") < toggle.index("self.phone.start()"), "подсказка должна быть до запуска"


# ---------- сленг: dc, ds, vc, mic ----------

def test_discord_slang():
    """dc/ds -> Discord, vc, mic в общем словаре; «add me on dc» переводится с Discord, «dc?» -> Discord"""
    import core
    import slang
    from helpers import FakeTranslator, use_fake_translator
    common = slang.load(paths.bundled("profiles", paths.COMMON_SLANG))
    for key, meaning in (("dc", "Discord"), ("ds", "Discord"), ("vc", "голосовой чат"), ("mic", "микрофон")):
        equal(common.get(key), meaning, key)
    equal(slang.names(common), {"dc": "Discord", "ds": "Discord"}, "сокращения-названия")
    # Переводчик видит метку вместо dc и не может сделать из него «округ Колумбия» или «постоянный ток».
    fake = FakeTranslator({"add me on [1]": ("добавь меня в [1]", "en", 0.99),
                           "add me on dc": ("добавь меня на постоянном токе", "en", 0.99)})
    use_fake_translator(fake)
    c = core.Core({"name": "War Thunder", "my_language": "ru", "protect": {}})
    c.slang = common
    result = c.process({"nick": "Bob", "text": "add me on dc", "enemy": False, "mode": ""})
    equal(result["translation"], "добавь меня в Discord", "перевод")
    assert all("dc" not in call[0].split() for call in fake.calls), f"dc ушёл переводчику: {fake.calls}"
    for text in ("dc?", "DC", "ds"):
        result = c.process({"nick": "Ann", "text": text, "enemy": False, "mode": ""})
        equal(result["translation"], "Discord", text)
    result = c.process({"nick": "Bob", "text": "mic broken, vc later", "enemy": False, "mode": ""})
    for note in ("vc = голосовой чат", "mic = микрофон"):
        assert note in result["slang"], f"нет пояснения {note}: {result['slang']}"
    # Внутри слов dc не трогается.
    hidden, saved = __import__("protect").hide("dcs abcdc dc", {"enabled": False, "names": {"dc": "Discord"}})
    equal((hidden, saved), ("dcs abcdc [1]", {"1": "Discord"}), "только отдельное слово")


def test_new_slang_added_once_for_old_users():
    """У того, кто ставил раньше, dc/ds/vc/mic добавляются в общий словарь один раз; удалённые не возвращаются"""
    import slang
    target = os.path.join(paths.PROFILES, paths.COMMON_SLANG)
    saved_settings = open(paths.SETTINGS, encoding="utf-8").read() if os.path.exists(paths.SETTINGS) else None
    saved_slang = open(target, encoding="utf-8").read() if os.path.exists(target) else None
    try:
        os.makedirs(paths.PROFILES, exist_ok=True)
        slang.save(target, {"gg": "моя запись", "dc": "мой вариант"})
        with open(paths.SETTINGS, "w", encoding="utf-8") as file:
            json.dump({"game": "War Thunder"}, file)
        equal(paths.add_new_common_slang(), 3, "добавлено (dc уже свой)")
        mine = slang.load(target)
        equal((mine["gg"], mine["dc"], mine["ds"], mine["mic"]), ("моя запись", "мой вариант", "Discord", "микрофон"),
              "свои записи не тронуты")
        del mine["mic"]
        slang.save(target, mine)
        equal(paths.add_new_common_slang(), 0, "второй раз")
        assert "mic" not in slang.load(target), "удалённая запись вернулась"
        # Новый игрок: settings.json ещё нет — его не создаём (по нему узнаётся первый запуск).
        os.remove(paths.SETTINGS)
        paths.add_new_common_slang()
        assert not os.path.exists(paths.SETTINGS), "settings.json не должен появляться"
    finally:
        for path, text in ((paths.SETTINGS, saved_settings), (target, saved_slang)):
            if text is None:
                if os.path.exists(path):
                    os.remove(path)
            else:
                with open(path, "w", encoding="utf-8") as file:
                    file.write(text)
