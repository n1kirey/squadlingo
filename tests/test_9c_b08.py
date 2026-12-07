"""b0.8: языки интерфейса (ru, en, es, zh, ja)"""

import contextlib
import io
import json
import os
import re
import shutil
import types

import tkinter as tk

import paths
import ui
from helpers import SOURCES, equal

# Окна строим как в программе: с учётом масштаба экрана (125%, 150%…), иначе проверка
# «всё помещается» не увидит обрезанных надписей на таких экранах.
try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

BUILT_IN = ["en", "ru", "es", "zh", "ja"]
KEY = re.compile(r"^[a-z_]+(\.[a-z0-9_]+)+$")          # так выглядит ключ надписи
LEFT_FIELD = re.compile(r"\{[a-z_]+\}")                   # неподставленная подстановка
CYRILLIC = re.compile("[а-яА-ЯёЁ]")
# Кириллица, которая может остаться и в чужом языке: надпись из самой игры.
CYRILLIC_ALLOWED = ["ОТКРЫТЬ ЧАТ"]


def builtin(code):
    with open(os.path.join(SOURCES, "lang", f"ui_{code}.json"), encoding="utf-8") as file:
        return json.load(file)


@contextlib.contextmanager
def language(code):
    """Временно включает язык; после проверки — снова русский (старые проверки на русском)."""
    try:
        ui.set_language(code)
        yield
    finally:
        ui.set_language("ru")


def user_lang_folder():
    assert "app_tests_" in paths.DATA, f"проверка запущена не во временной папке: {paths.DATA}"
    folder = ui.user_folder()
    os.makedirs(folder, exist_ok=True)
    return folder


def write_user_file(name, text):
    path = os.path.join(user_lang_folder(), name)
    with open(path, "w", encoding="utf-8") as file:
        file.write(text)
    return path


# ---------- файлы языков ----------

def test_all_languages_have_all_strings():
    """Во всех языках есть все строки английского, ни одной пустой"""
    english = builtin("en")
    for code in BUILT_IN:
        strings = builtin(code)
        missing = sorted(set(english) - set(strings))
        assert not missing, f"{code}: нет строк {missing[:10]}"
        extra = sorted(set(strings) - set(english))
        assert not extra, f"{code}: лишние строки (нет в эталоне ui_en.json) {extra[:10]}"
        empty = [key for key, text in strings.items() if not text.strip()]
        assert not empty, f"{code}: пустые строки {empty[:10]}"


def test_placeholders_not_lost():
    """Подстановки {nick}, {n}… во всех языках те же, что в английском"""
    english = builtin("en")
    for code in BUILT_IN:
        strings = builtin(code)
        for key, text in english.items():
            equal(ui.fields(strings[key]), ui.fields(text), f"{code}: подстановки в «{key}»")


def test_placeholder_check_catches_loss():
    """Проверка подстановок замечает потерянную {n} (сама проверка работает)"""
    english = builtin("en")["window.hidden"]
    broken = builtin("es")["window.hidden"].replace("{n}", "5")
    assert ui.fields(broken) != ui.fields(english), "потеря {n} должна быть заметна"


def test_language_names():
    """Каждый язык называется на себе самом"""
    names = {code: builtin(code)["language.name"] for code in BUILT_IN}
    equal(names["en"], "English", "английский")
    equal(names["ru"], "Русский", "русский")
    equal(names["es"], "Español", "испанский")
    equal(names["ja"], "日本語", "японский")
    assert names["zh"].startswith("中文"), f"китайский: {names['zh']}"
    equal(list(ui.available())[:5], BUILT_IN, "порядок в меню")


def test_all_keys_in_code_exist():
    """Каждый ключ из кода (t("…"), страница телефона) есть в ui_en.json"""
    english = builtin("en")
    used = set()
    for name in os.listdir(SOURCES):
        if name.endswith(".py"):
            with open(os.path.join(SOURCES, name), encoding="utf-8") as file:
                text = file.read()
            used |= set(re.findall(r"""\bt\(["']([\w.]+)["']""", text))
            used |= set(re.findall(r"@@([\w.]+)@@", text))
    # Без «@@ключ@@» из пояснений и без начал составных ключей («area.kind_» + вид).
    used = {key for key in used if KEY.match(key) and not key.endswith("_")}
    # Ключи, которые код собирает из частей.
    import filters
    import hotkey_settings
    import languages
    import main
    import source_screen
    import translators
    import webapi
    import translator_deepl
    import translator_microsoft
    for name, engine in translators.ENGINES.items():
        used |= {"engine." + name, "engine_short." + name}
        if engine.has_note:
            used.add("engine." + name + ".note")
    used |= {"mode." + m for m in ("team", "all", "squad", "private")}
    used |= {"ocr_lang." + code for code in source_screen.OCR_LANGS}
    used |= {"area.kind_" + kind for kind in ("message", "continuation", "system", "time", "anchor", "orphan")}
    used |= {"share.source_" + kind for kind in main.SOURCES}
    used |= {languages.LANGUAGES[code][1] for code in languages.LANGUAGES}
    used |= set(webapi.REASONS.values()) | set(translator_deepl.REASONS.values()) \
        | set(translator_microsoft.REASONS.values())
    used |= set(main.DEFAULT_OVERLAY_RULES.values())
    used |= {key for _, key, _ in hotkey_settings.FUNCTIONS}
    for action in ("hide", "raw"):
        assert filters.action_name(action) != "blacklist.action_" + action, action
    missing = sorted(key for key in used if key not in english)
    assert not missing, f"нет в ui_en.json: {missing}"


def test_warnings_complete_in_every_language():
    """Предупреждения про античит и оверлей: в каждом языке те же абзацы и факты"""
    english = builtin("en")
    for code in BUILT_IN:
        strings = builtin(code)
        for key in ("warn.anticheat_helldivers_2", "warn.anticheat_default", "warn.overlay_war_thunder",
                    "overlay_warn.rules", "overlay_warn.text"):
            equal(strings[key].count("\n\n"), english[key].count("\n\n"), f"{code}: абзацы в «{key}»")
        hd2 = strings["warn.anticheat_helldivers_2"]
        for fact in ("Helldivers 2", "Easy Anti-Cheat", "2026", "20"):
            assert fact in hd2, f"{code}: в предупреждении Helldivers 2 нет «{fact}»"
        assert "Gaijin" in strings["warn.overlay_war_thunder"], f"{code}: нет Gaijin"
        assert "War Thunder" in strings["warn.overlay_war_thunder"], f"{code}: нет War Thunder"


# ---------- выбор языка ----------

def test_english_fallback_for_missing_string():
    """Строки нет в выбранном языке — берётся английская, нет и там — сам ключ"""
    write_user_file("ui_xx.json", json.dumps({"language.name": "Test", "common.save": "SAVE-XX"}))
    try:
        with language("xx"):
            equal(ui.language(), "xx", "язык включён")
            equal(ui.t("common.save"), "SAVE-XX", "своя строка")
            equal(ui.t("common.cancel"), builtin("en")["common.cancel"], "нет строки — английская")
            equal(ui.t("no.such.key"), "no.such.key", "нет нигде — ключ")
    finally:
        os.remove(os.path.join(user_lang_folder(), "ui_xx.json"))


def test_user_language_file_appears():
    """Свой файл ui_<код>.json в %APPDATA%\\<APP_NAME>\\lang сам появляется в списке языков"""
    write_user_file("ui_uk.json", json.dumps({"language.name": "Українська", "common.save": "Зберегти"},
                                             ensure_ascii=False))
    try:
        equal(ui.available().get("uk"), "Українська", "в меню")
        with language("uk"):
            equal(ui.language(), "uk", "включается")
            equal(ui.t("common.save"), "Зберегти", "строка из файла")
    finally:
        os.remove(os.path.join(user_lang_folder(), "ui_uk.json"))


def test_broken_language_file_does_not_crash():
    """Испорченный файл языка: программа не падает, пишет причину, берёт язык по умолчанию"""
    cases = {
        "ui_xx.json": "{не JSON",                                     # не JSON
        "ui_yy.json": json.dumps(["список", "а не словарь"]),         # не тот вид
        "ui_zz.json": json.dumps({"language.name": "Z", "foo": "1"}),  # ни одной строки программы
    }
    try:
        for name, text in cases.items():
            write_user_file(name, text)
            code = name[3:5]
            log = io.StringIO()
            with contextlib.redirect_stdout(log), language(code):
                equal(ui.language(), "en", f"{name}: язык по умолчанию")
                equal(ui.t("common.save"), builtin("en")["common.save"], f"{name}: надписи есть")
            assert name in log.getvalue(), f"{name}: причина не записана в журнал: {log.getvalue()!r}"
            with contextlib.redirect_stdout(io.StringIO()):
                listed = ui.available()
            assert code not in listed, f"{name}: испорченный файл не должен быть в меню"
        # Испорчен свой файл поверх встроенного — берётся встроенный.
        write_user_file("ui_ja.json", "{испорчен")
        with contextlib.redirect_stdout(io.StringIO()), language("ja"):
            equal(ui.language(), "ja", "встроенный японский")
            equal(ui.t("common.save"), builtin("ja")["common.save"], "строки встроенного японского")
    finally:
        for name in list(cases) + ["ui_ja.json"]:
            path = os.path.join(user_lang_folder(), name)
            if os.path.exists(path):
                os.remove(path)


def test_initial_language():
    """Первый запуск — язык Windows; кто пользовался программой раньше — русский; выбранный — он"""
    equal(ui.initial_language({"ui_language": "es"}), "es", "выбранный раньше")
    equal(ui.initial_language({"game": "War Thunder"}), "ru", "настройки до b0.8")
    old = ui.windows_language
    try:
        ui.windows_language = lambda: "ja"
        equal(ui.initial_language({}), "ja", "первый запуск")
    finally:
        ui.windows_language = old
    for langid, code in [(0x0419, "ru"), (0x0409, "en"), (0x0809, "en"), (0x0C0A, "es"), (0x080A, "es"),
                         (0x0804, "zh"), (0x0411, "ja"), (0x0415, None), (0x0422, None)]:
        equal(ui.language_for_langid(langid), code, f"LANGID {langid:#06x}")
    assert ui.windows_language() in BUILT_IN, "язык этой Windows -> один из встроенных"


def test_t_keeps_values_and_braces():
    """t(): подстановки вставляются на любом языке, чужие фигурные скобки не ломают"""
    for code in BUILT_IN:
        with language(code):
            text = ui.t("window.hidden", n=7)
            assert "7" in text and "{n}" not in text, f"{code}: {text}"
            text = ui.t("catalog.to", nick="Ivan_{x}", lang="en")
            assert "Ivan_{x}" in text, f"{code}: {text}"
            equal(ui.t("slang.expected_dict"), builtin(code)["slang.expected_dict"], f"{code}: скобки JSON")


def test_profile_warning_follows_language():
    """Предупреждение из профиля Helldivers 2 по умолчанию — на языке интерфейса, своё — как есть"""
    with open(os.path.join(SOURCES, "profiles", "helldivers_2.json"), encoding="utf-8") as file:
        profile_text = json.load(file)["anticheat_warning"]
    with language("en"):
        equal(ui.standard_text(profile_text, "warn.anticheat_helldivers_2"),
              builtin("en")["warn.anticheat_helldivers_2"], "профиль по умолчанию -> английский")
    with language("ja"):
        equal(ui.standard_text(profile_text, "warn.anticheat_helldivers_2"),
              builtin("ja")["warn.anticheat_helldivers_2"], "-> японский")
        equal(ui.standard_text("Мой текст", "warn.anticheat_helldivers_2"), "Мой текст", "свой текст")
        equal(ui.standard_text("", "warn.anticheat_helldivers_2"), "", "пусто")


def test_fonts_for_cjk():
    """Китайский и японский — свои шрифты; остальные — общий"""
    import theme
    for code, wanted in [("zh", "Microsoft YaHei UI"), ("ja", "Yu Gothic UI"), ("en", None), ("ru", None)]:
        with language(code):
            equal(ui.font_family(), wanted, f"{code}: шрифт")
    root = tk.Tk()
    root.withdraw()
    try:
        from tkinter import font as tkfont
        installed = set(tkfont.families())
        with language("ja"):
            if "Yu Gothic UI" in installed:
                equal(theme.family(), "Yu Gothic UI", "японский в теме")
        with language("en"):
            assert theme.family() != "Yu Gothic UI", "у английского свой шрифт"
    finally:
        root.destroy()


# ---------- сборка ----------

def test_lang_folder_in_build():
    """Папка lang есть в app.spec, рядом с кодом и в собранной программе (если она уже собрана)"""
    with open(os.path.join(SOURCES, "app.spec"), encoding="utf-8") as file:
        assert '("lang", "lang")' in file.read(), "app.spec не кладёт lang в сборку"
    equal(os.path.normcase(ui.bundled_folder()), os.path.normcase(os.path.join(SOURCES, "lang")),
          "папка языков у исходников")
    for code in BUILT_IN:
        assert os.path.exists(paths.bundled("lang", f"ui_{code}.json")), f"нет ui_{code}.json"
    built = os.path.join(SOURCES, "..", paths.APP_NAME, "_internal", "lang")
    if os.path.isdir(os.path.join(SOURCES, "..", paths.APP_NAME)):
        for code in BUILT_IN:
            path = os.path.join(built, f"ui_{code}.json")
            assert os.path.exists(path), f"в собранной программе нет {path}"
            with open(path, encoding="utf-8") as file:
                equal(json.load(file), builtin(code), f"ui_{code}.json в сборке совпадает с исходником")
        # Сама собранная программа находит языки (служебный запуск без окон; настройки не читает и не пишет).
        exe = os.path.join(SOURCES, "..", paths.APP_NAME, paths.APP_NAME + ".exe")
        out = os.path.join(paths.DATA, "selftest_lang.json")
        env = dict(os.environ, **{paths.env("SELFTEST_LANG"): "ja", paths.env("SELFTEST_OUT"): out})
        import subprocess
        subprocess.run([exe], env=env, timeout=120, creationflags=0x08000000)
        with open(out, encoding="utf-8") as file:
            found = json.load(file)
        equal(list(found["available"])[:5], BUILT_IN, "языки в собранной программе")
        equal(found["set"], "ja", "японский включается в собранной программе")
        assert found["save"] and found["save"] != "common.save", f"надпись в собранной программе: {found['save']!r}"


# ---------- окна на каждом языке (скрыто, без показа на экране) ----------

# Снимки окон (tests/screens_ui.py): функция(окно) вызывается для каждого проверенного окна.
ON_WINDOW = None
# Заданный окну размер «ШxВ» (скрытое окно своего размера не знает, поэтому запоминаем).
SIZES = {}


@contextlib.contextmanager
def hidden_windows(hidden=True):
    """Все окна создаются скрытыми: на экране ничего не появляется (можно и во время игры).
    Модальные окна вместо ожидания сразу проверяются и закрываются.
    hidden=False — только для снимков окон (screens_ui.py), когда игра не запущена."""
    import titlebar
    saved = (tk.Tk.__init__, tk.Toplevel.__init__, tk.Wm.deiconify, tk.Wm.wm_deiconify,
             tk.Misc.grab_set, tk.Misc.wait_window, titlebar.CUSTOM, tk.Wm.geometry, tk.Wm.wm_geometry)
    original_geometry = tk.Wm.wm_geometry

    def geometry(self, new=None):
        if new and "x" in new.split("+")[0]:
            SIZES[str(self)] = int(new.split("x")[0])
        return original_geometry(self, new)
    original_tk, original_top = tk.Tk.__init__, tk.Toplevel.__init__
    modal = []

    def tk_init(self, *args, **kwargs):
        original_tk(self, *args, **kwargs)
        if hidden:
            self.withdraw()

    def top_init(self, *args, **kwargs):
        original_top(self, *args, **kwargs)
        if hidden:
            self.withdraw()

    def wait(self, window=None):
        window = window or self
        modal.append(check_window(window))
        window.destroy()

    tk.Tk.__init__, tk.Toplevel.__init__ = tk_init, top_init
    if hidden:
        tk.Wm.deiconify = tk.Wm.wm_deiconify = lambda self: None
    tk.Misc.grab_set = lambda self: None
    tk.Misc.wait_window = wait
    tk.Wm.geometry = tk.Wm.wm_geometry = geometry
    if hidden:
        titlebar.CUSTOM = False          # без вмешательства в окна Windows
    try:
        yield modal
    finally:
        (tk.Tk.__init__, tk.Toplevel.__init__, tk.Wm.deiconify, tk.Wm.wm_deiconify,
         tk.Misc.grab_set, tk.Misc.wait_window, titlebar.CUSTOM, tk.Wm.geometry, tk.Wm.wm_geometry) = saved


def texts(widget):
    """Все надписи окна: (класс, текст)."""
    found = []
    for child in widget.winfo_children():
        for option in ("text", "label"):
            try:
                value = str(child.cget(option))
            except tk.TclError:
                continue
            if value:
                found.append((child.winfo_class(), value))
        if child.winfo_class() == "Menu":
            found += menu_texts(child)
        found += texts(child)
    return found


def menu_texts(menu):
    found = []
    last = menu.index("end")
    for index in range(0 if last is None else last + 1):
        if menu.type(index) in ("command", "cascade"):
            found.append(("Menu", menu.entrycget(index, "label")))
    return found


def check_texts(found, where):
    """Надписи не пустые ключи, без неподставленных {…}, на чужом языке без кириллицы."""
    english = builtin("en")
    problems = []
    for kind, text in found:
        if KEY.match(text) and text in english:
            problems.append(f"{kind}: ключ вместо надписи «{text}»")
        if LEFT_FIELD.search(text):
            problems.append(f"{kind}: неподставленная подстановка «{text}»")
        rest = text
        for allowed in CYRILLIC_ALLOWED + list(ui.available().values()):   # «Русский» в меню языков
            rest = rest.replace(allowed, "")
        if ui.language() != "ru" and CYRILLIC.search(rest):
            problems.append(f"{kind}: русский текст «{text[:60]}»")
    assert not problems, f"{where} [{ui.language()}]: " + "; ".join(problems[:5])


def check_window(window):
    """Надписи окна в порядке, и содержимое помещается по ширине окна."""
    window.update_idletasks()
    found = texts(window)
    check_texts(found, window.title() or window.winfo_class())
    need, width = window.winfo_reqwidth(), window.winfo_width()
    if width <= 1 and str(window) in SIZES:
        width = SIZES[str(window)]          # скрытое окно: размер, который ему задали
    assert need <= max(width, 1) + 2 or width <= 1, \
        f"«{window.title()}» [{ui.language()}]: содержимому нужно {need} пикс., а окно {width}"
    # Окно без заданного размера растёт под надписи: оно должно помещаться на экране 1280×720.
    assert need <= 1260, f"«{window.title()}» [{ui.language()}]: окно шире экрана ({need} пикс.)"
    if ON_WINDOW:
        ON_WINDOW(window)
    if os.environ.get(paths.env("UI_SIZES")):
        print(f"      {ui.language()} {window.title()[:40]:40} {need}×{window.winfo_reqheight()} / {width}")
    return window.title(), found


def build_all_windows(log):
    """Создаёт все окна программы (скрыто) и проверяет их."""
    import bugreport
    import dialogs
    import main
    import titlebar
    from blacklist_window import BlacklistEditor, ask_rule
    from hotkey_settings import HotkeySettings
    from overlay import Overlay
    from phrases_editor import PhrasesEditor
    from popups import CatalogPopup, ReplyPopup
    from slang_editor import SlangEditor
    from source_settings import SourceSettings
    from translator_settings import TranslatorSettings
    from window import ChatWindow

    folder = os.path.join(paths.DATA, "ui_windows")
    os.makedirs(folder, exist_ok=True)
    phrases_path = os.path.join(folder, "phrases.json")
    with open(phrases_path, "w", encoding="utf-8") as file:
        json.dump([{"text": "gg"}, {"folder": "Team", "items": [{"text": "help"}]}], file)
    slang_path = os.path.join(folder, "slang.json")
    with open(slang_path, "w", encoding="utf-8") as file:
        json.dump({"rtb": "return to base"}, file)

    profile = {"name": "Helldivers 2", "source": {"type": "screen", "screen": {"regions": [
        {"name": "Mission", "box": [0.1, 0.5, 0.4, 0.9]}]}, "log": {"path": "", "encoding": "utf-8"}},
        "blacklist": [{"kind": "nick", "value": "spammer", "action": "hide"}]}

    # Главное окно с настоящими меню программы.
    fake = types.SimpleNamespace()
    window = ChatWindow(profile, lambda nick, lang: None,
                        [(ui.t("main.reply_button", key="F8"), None), (ui.t("main.phrases_button", key="F9"), None)],
                        [(ui.t("menu.game"), list), (ui.t("menu.output"), list), (ui.t("menu.settings"), list)])
    root = window.root
    window.titlebar.set_title(f"{paths.APP_NAME} {paths.VERSION} — Helldivers 2")      # как в main.py
    window.show_info(ui.t("main.demo_hint"))
    window.add_hidden(3)
    window.set_status(ui.t("status.waiting") + " · " + ui.t("status.keys", reply="F8", phrases="F9"))
    window.add_message({"uid": 1, "nick": "Ivan", "text": "hi", "translation": "Hi", "note": "", "lang": "en",
                        "enemy": False, "mode": ui.t("mode.team"), "kind": "team", "slang": []})
    log.append(check_window(root))

    app = main.App.__new__(main.App)
    app.game, app.profile, app.window = "Helldivers 2", profile, window
    app.phone = types.SimpleNamespace(running=False, address=lambda: "http://192.168.0.2:8765", code="123456")
    app.overlay, app.tool_running = None, False
    app.hotkey_names = dict(main.DEFAULT_HOTKEYS)
    for items in (app.game_menu(), app.output_menu(), app.settings_menu(), app.tools_menu(),
                  app.language_menu()):
        labels = []
        for item in items:
            if item:
                labels.append(("Menu", item[0]))
                if isinstance(item[1], list):
                    labels += [("Menu", sub[0]) for sub in item[1] if sub]
        check_texts(labels, "меню")
    menu_labels = [item[0] for item in app.language_menu() if item]
    for name in ui.available().values():
        assert any(name in label for label in menu_labels), f"в меню языков нет «{name}»"
    check_texts([("Text", app.phone_info())], "строка телефона")

    recipients = [{"nick": ui.t("main.everyone"), "lang": "en"}, {"nick": "Ivan", "lang": "pl"}]
    popups = [ReplyPopup(root, recipients, lambda *a: None, lambda: None)]
    popups.append(CatalogPopup(root, [{"text": "gg"}], recipients, "ru", lambda *a: None, lambda: None))
    for popup in popups:
        log.append(check_window(popup.top))
        popup.top.destroy()

    windows = [
        HotkeySettings(root, main.DEFAULT_HOTKEYS, lambda keys: ({}, keys)).top,
        TranslatorSettings(root, profile, lambda: None).top,
        SourceSettings(root, profile, lambda: None).top,
        PhrasesEditor(root, phrases_path, lambda items: None).top,
        SlangEditor(root, [(ui.t("main.common_slang"), slang_path), ("Helldivers 2", slang_path)],
                    lambda items=None: None).top,
        BlacklistEditor(root, profile["blacklist"], [{"nick": "spammer", "text": "buy gold"}],
                        lambda rules: None).top,
        main.ToolWindow(root, ui.t("tool.translators_title"), lambda out: None, lambda: None).top,
        bugreport.show(root, bugreport.build(game="War Thunder", source_type="war_thunder_localhost",
                                             log_path=os.path.join(folder, "no.log"), keys=[])),
    ]
    overlay = Overlay(root, {"x": 10, "y": 10, "width": 400, "height": 200}, lambda *a: None)
    overlay.start_setup()
    windows.append(overlay.top)
    for top in windows:
        log.append(check_window(top))
        top.destroy()

    # Модальные окна (проверяются в hidden_windows вместо ожидания).
    ask_rule(root, {"nick": "spammer", "text": "buy gold"})
    dialogs.ask_choice(ui.t("main.import_title"), ui.t("main.import_summary", game="X", source="Y",
                       process=ui.t("main.not_set"), phrases=2, slang=3),
                       [("new", ui.t("main.do_import")), ("cancel", ui.t("common.cancel"))], root)
    dialogs.show_text(ui.t("main.demo_title"), ui.t("main.demo_need_source"), root)
    titlebar.ask_string(ui.t("main.nick_title"), ui.t("main.nick_ask"), parent=root)
    root.destroy()


def test_windows_in_every_language():
    """Все окна строятся на каждом языке: без ключей вместо надписей, без русского в чужом языке, всё помещается"""
    import main
    saved_settings = main.load_settings
    main.load_settings = lambda: {}
    try:
        for code in BUILT_IN:
            with hidden_windows() as modal, language(code):
                log = []
                build_all_windows(log)
                assert len(modal) == 4, f"{code}: проверено модальных окон {len(modal)} из 4"
                assert len(log) >= 11, f"{code}: проверено окон {len(log)}"
    finally:
        main.load_settings = saved_settings
