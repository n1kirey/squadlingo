# Переводчик игрового чата (название — paths.APP_NAME): всё в одном приложении.
#
# Запуск из исходников:  python main.py
# Собранная программа:   <APP_NAME>\<APP_NAME>.exe (собрать: собрать.bat)
#
# Как устроено:
#   - фоновый поток раз в секунду спрашивает у игры новые сообщения,
#     переводит их и кладёт в очередь;
#   - окно забирает готовые сообщения из очереди и показывает их;
#   - горячие клавиши открывают окно ответа и каталог фраз,
#     перевод ответа кладётся в буфер обмена;
#   - сообщения показываются в окне (можно на втором мониторе), а по желанию
#     ещё на странице для телефона и в оверлее поверх игры;
#   - игра выбирается в меню «Игра», без перезапуска программы;
#   - меню «Инструменты»: сравнения переводчиков и OCR, проверка без игры.
# Ваши настройки лежат в %APPDATA%\<APP_NAME> (см. paths.py), поэтому новые версии
# программы их не теряют.
# Перевод всегда идёт в фоновых потоках, поэтому окна не «зависают».

import copy
import json
import multiprocessing
import os
import queue
import sys
import threading
import time

import tkinter as tk
from tkinter import filedialog, messagebox

import dialogs
import filters
import hotkeys
import logs
import paths
import profile_share
import theme
import titlebar
import monitors
import phrases
import slang
import translators
import ui
import updates
from core import Core
from overlay import Overlay
import phone_server
from phone_server import PhoneServer
from phrases_editor import PhrasesEditor
from popups import CatalogPopup, ReplyPopup
from slang_editor import SlangEditor
from blacklist_window import BlacklistEditor, ask_rule
from translator_settings import TranslatorSettings
from source_screen import ScreenSource
from source_war_thunder import WarThunderSource
from source_log import LogFileSource
import processes
from source_settings import SourceSettings
from hotkey_settings import HotkeySettings
from window import ChatWindow
from fake_war_thunder import FakeServer
from ui import t

# Имитатор War Thunder для «Инструменты → Проверка без игры».
# Один на всю программу: продолжает работать при смене игры.
FAKE = FakeServer()

# Проверка обновлений — один раз за запуск программы (не при каждой смене игры).
UPDATE = {"checked": False, "found": None}

# Источники чата, которые знает программа. Тип указывается в профиле игры.
SOURCES = {
    "war_thunder_localhost": WarThunderSource,
    "screen": ScreenSource,
    "log_file": LogFileSource,
}

DEFAULT_HOTKEYS = {"reply": "F8", "phrases": "F9", "compact": "F11", "read_once": "F10"}

# Имя процесса игры для автовыбора профиля и паузы при свёрнутой игре
# (если в профиле нет поля "process").
DEFAULT_PROCESS = {"War Thunder": "aces.exe", "Helldivers 2": "helldivers2.exe"}

# Что сказать про правила игры перед включением оверлея (если в профиле нет поля
# "overlay_warning"). Для других игр — общий текст (phone_server.overlay_warning).
# Значение — ключ надписи в lang/ui_*.json.
DEFAULT_OVERLAY_RULES = {
    "War Thunder": "warn.overlay_war_thunder",
}


def game_processes():
    """{игра: имя процесса} по всем профилям."""
    result = {}
    for game, name in paths.games().items():
        try:
            profile = load_profile(os.path.join(paths.PROFILES, name))
        except (OSError, ValueError):
            continue
        result[game] = profile.get("process") or DEFAULT_PROCESS.get(game, "")
    return result


def qr_matrix(text):
    """QR-код как список строк из 0 и 1. Нужна библиотека segno
    (pip install segno). Без неё возвращает None, и QR просто не показывается."""
    try:
        import segno
    except ImportError:
        return None
    return [list(row) for row in segno.make(text, error="m").matrix]


def game_slang_dictionaries():
    """Вкладки «Словаря сленга»: [("Общий", путь), (игра, путь), ...]."""
    result = [(t("main.common_slang"), os.path.join(paths.PROFILES, paths.COMMON_SLANG))]
    for game, name in paths.games().items():
        try:
            profile = load_profile(os.path.join(paths.PROFILES, name))
        except (OSError, ValueError):
            continue
        stem = os.path.splitext(name)[0]
        result.append((game, os.path.join(paths.PROFILES, profile.get("slang_file", stem + "_slang.json"))))
    return result


def load_profile(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def save_profile(path, profile):
    with open(path, "w", encoding="utf-8") as file:
        json.dump(profile, file, ensure_ascii=False, indent=4)


def developer_mode():
    """Меню «Инструменты» (сравнения переводчиков и OCR) — только для разработчика:
    в settings.json "developer": true. По умолчанию выключено."""
    if getattr(sys, "frozen", False):
        return False            # в собранной программе для игроков служебного нет вовсе
    return bool(load_settings().get("developer", False))


def demo_hint():
    return t("main.demo_hint")


def about_text():
    """Текст окна «О программе»."""
    build = {"full": t("about.build_full"), "lite": t("about.build_lite")}.get(paths.flavor(), t("about.build_source"))
    return t("about.text", subtitle=paths.APP_SUBTITLE, version=paths.VERSION, build=build,
             repo=f"github.com/{paths.REPO}")


def firewall_hint():
    return t("main.phone_firewall")


def take_firewall_hint(settings):
    """Подсказку про брандмауэр показываем один раз — перед первым включением страницы телефона."""
    if settings.get("phone_firewall_hint_shown"):
        return False
    settings["phone_firewall_hint_shown"] = True
    return True


def take_demo_hint(settings):
    """Подсказку про демо показываем один раз: True — показать сейчас (флаг ставится)."""
    if settings.get("demo_hint_shown"):
        return False
    settings["demo_hint_shown"] = True
    return True


def load_settings():
    """Общие настройки программы (пока только последняя выбранная игра)."""
    try:
        with open(paths.SETTINGS, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


def save_settings(settings):
    with open(paths.SETTINGS, "w", encoding="utf-8") as file:
        json.dump(settings, file, ensure_ascii=False, indent=4)


class ToolWindow:
    """Окно, где виден ход сравнения (переводчиков или OCR).
    Сравнение идёт в фоновом потоке, строки приходят через очередь."""

    def __init__(self, root, title, job, on_finish):
        """job(out) делает работу и пишет ход через out(...)."""
        self.lines = queue.Queue()
        self.done = False
        self.on_finish = on_finish
        self.top = tk.Toplevel(root)
        self.top.title(title)
        self.top.geometry(theme.size(self.top, 720, 420))
        # Своя полоса заголовка; содержимое окна кладём в self.content.
        self.titlebar = titlebar.decorate(self.top)
        self.content = self.titlebar.body
        self.text = tk.Text(self.content, wrap="word", relief="flat", padx=10, pady=8)
        self.text.pack(fill="both", expand=True)
        self.top.protocol("WM_DELETE_WINDOW", self.close)

        def run():
            try:
                path = job(self.out)
                self.out("\n" + t("tool.done") + (" " + t("tool.table_opened") if path else ""))
            except Exception as error:
                self.out("\n" + t("tool.error", error=error))
            self.done = True
        threading.Thread(target=run, daemon=True).start()
        self.job = None
        self.top.bind("<Destroy>", self.destroyed)
        self.poll()

    def destroyed(self, event):
        if event.widget is self.top and self.job:
            self.top.after_cancel(self.job)
            self.job = None
            if not self.done:
                self.on_finish()   # окно закрыли раньше: можно запускать новое сравнение

    def out(self, *parts):
        self.lines.put(" ".join(str(part) for part in parts))

    def poll(self):
        if not self.top.winfo_exists():
            return
        while not self.lines.empty():
            self.text.insert("end", self.lines.get() + "\n")
            self.text.see("end")
        if self.done and self.lines.empty():
            self.job = None
            self.on_finish()
        else:
            self.job = self.top.after(200, self.poll)

    def close(self):
        if not self.done and not messagebox.askyesno(
                t("tool.compare"), t("tool.still_running"),
                parent=self.top):
            return
        self.top.destroy()


class App:
    def __init__(self, game, profile, profile_path):
        self.game = game
        self.next_game = None            # игра, на которую переключиться после закрытия окна
        self.running = True              # False — фоновый поток заканчивает работу
        self.tool_running = False        # идёт сравнение (одновременно только одно)
        self.queue_job = None            # отложенная проверка очереди (after)
        self.watch_job = None            # отложенная проверка запущенных игр
        self.watcher = None
        self.minimized = False           # окно игры свёрнуто (кэш на 2 секунды)
        self.minimized_checked = 0
        self.profile = profile
        self.profile_path = profile_path
        self.display = profile.setdefault("display", {})
        self.core = Core(profile)
        translators.configure(profile)

        self.source = None               # создаётся в run(), после вопроса про античит
        self.source_changed = False      # фоновый поток должен пересоздать источник

        self.to_window = queue.Queue()   # фоновые потоки -> окно
        self.to_worker = queue.Queue()   # окно -> фоновый поток (ручной выбор языка)
        self.next_uid = 1
        self.history = []                # копии последних сообщений для повторного перевода
        self.hidden_messages = []        # последние скрытые чёрным списком (для окна списка)
        self.reply_number = 0            # сколько ответов скопировано (для обратного перевода)

        # Свои фразы этой игры. У новой игры (профиль без этих полей) файлы
        # называются по имени профиля: my_game.json -> my_game_phrases.json.
        folder = os.path.dirname(os.path.abspath(profile_path))
        stem = os.path.splitext(os.path.basename(profile_path))[0]
        self.phrases_path = os.path.join(folder, profile.get("phrases_file", stem + "_phrases.json"))
        self.phrases = phrases.load(self.phrases_path)
        self.pretranslated = set()       # языки, на которые фразы уже переведены заранее

        # Сленг: общий словарь + словарь этой игры (значение игры главнее).
        self.slang_path = os.path.join(folder, profile.get("slang_file", stem + "_slang.json"))
        self.common_slang_path = os.path.join(folder, paths.COMMON_SLANG)
        self.load_slang()

        # Дополнительный вывод. Телефон всегда выключен при запуске.
        self.phone = PhoneServer(self.display.get("phone_port", 8765),
                                 self.phone_action, self.phone_state,
                                 phone_server.overlay_warning(self.overlay_rules()))
        self.overlay = None

        self.hotkey_names = dict(DEFAULT_HOTKEYS)
        self.hotkey_names.update(profile.get("hotkeys", {}))
        self.hotkey_service = hotkeys.HotkeyService(self.hotkey_pressed)
        self.hotkey_errors = {}
        self.popup = None                # открытое окно ответа или каталога
        self.return_to = None            # окно (игра), куда вернуть фокус после ответа

        self.window = ChatWindow(profile, self.language_chosen, [
            (t("main.reply_button", key=self.hotkey_names.get("reply", "")), lambda: self.open_popup("reply", None)),
            (t("main.phrases_button", key=self.hotkey_names.get("phrases", "")), lambda: self.open_popup("phrases", None)),
        ], [
            (t("menu.game"), self.game_menu),
            (t("menu.output"), self.output_menu),
            (t("menu.settings"), self.settings_menu),
        ] + ([(t("menu.tools"), self.tools_menu)] if developer_mode() else []))
        self.window.titlebar.set_title(f"{paths.APP_NAME} {paths.VERSION} — {game}")
        self.window.on_add_slang = self.add_slang_from_message
        self.window.on_blacklist = self.add_to_blacklist
        self.window.on_hidden_click = self.open_blacklist
        self.window.root.protocol("WM_DELETE_WINDOW", self.quit)

    # Вызывается окном, когда игрок выбрал язык в меню.
    def language_chosen(self, nick, lang):
        self.to_worker.put((nick, lang))

    # ---------- фоновый поток: чтение и перевод чата ----------

    # ---------- источник чата ----------

    def make_source(self):
        """Источник по настройкам профиля, или None, если игрок его не разрешил."""
        settings = self.profile["source"]
        if settings.get("type") == "screen" and not self.profile.get("screen_warning_accepted"):
            return None
        if settings.get("type") == "screen":
            return ScreenSource(settings, is_paused=self.game_minimized)
        return SOURCES[settings["type"]](settings)

    def game_minimized(self):
        """Свёрнуто ли окно игры (проверяем не чаще раза в 2 секунды)."""
        now = time.time()
        if now - self.minimized_checked >= 2:
            self.minimized_checked = now
            exe = self.profile.get("process") or DEFAULT_PROCESS.get(self.game, "")
            self.minimized = processes.is_minimized(exe)
        return self.minimized

    def stop_source(self, source):
        if source is not None and hasattr(source, "stop"):
            source.stop()

    def global_hotkeys(self, names=None):
        """Клавиши, которые занимаем у Windows. «Компактный режим» — только в окне;
        «Прочитать чат один раз» — только для источника «экран»."""
        names = names or self.hotkey_names
        screen = self.profile["source"].get("type") == "screen"
        return {n: k for n, k in names.items() if n != "compact" and (n != "read_once" or screen)}

    def show_hotkey_problem(self):
        """Если Windows не дала занять клавишу, говорим об этом и предлагаем другую."""
        if self.hotkey_errors:
            self.window.show_info(self.hotkey_problem_text())

    def hotkey_problem_text(self):
        return t("main.hotkey_busy", errors="; ".join(self.hotkey_errors.values()))

    def poll_seconds(self):
        settings = self.profile["source"]
        if settings.get("type") == "screen":
            return 0.3          # экран читается в своём потоке, здесь только забираем найденное
        if settings.get("type") == "log_file":
            return 0.5
        return settings.get("poll_seconds", 1.0)

    def confirm_screen_source(self):
        """Перед первым чтением экрана показываем предупреждение про античит игры."""
        settings = self.profile["source"]
        if settings.get("type") != "screen" or self.profile.get("screen_warning_accepted"):
            return True
        # Текст из профиля по умолчанию показываем на языке интерфейса; свой текст игрока — как есть.
        warning = ui.standard_text(self.profile.get("anticheat_warning"), "warn.anticheat_helldivers_2") \
            or t("warn.anticheat_default")
        agreed = messagebox.askyesno(t("main.screen_title", game=self.profile.get("name", "")),
                                     warning + "\n\n" + t("main.screen_enable"))
        if agreed:
            self.profile["screen_warning_accepted"] = True
            save_profile(self.profile_path, self.profile)
        return agreed

    def open_source_settings(self):
        SourceSettings(self.window.root, self.profile, self.source_saved)

    def source_saved(self):
        if not self.confirm_screen_source():
            self.profile["source"]["type"] = "war_thunder_localhost" if self.profile["source"].get("url") else "screen"
        save_profile(self.profile_path, self.profile)
        self.source_changed = True       # фоновый поток пересоздаст источник
        # Клавиша «Прочитать чат один раз» нужна только экрану: занимаем или освобождаем.
        self.apply_hotkeys(dict(self.hotkey_names))

    def open_region_picker(self):
        from region_picker import RegionPicker

        def done(box):
            screen = self.profile["source"].setdefault("screen", {})
            regions = screen.setdefault("regions", [])
            regions.append({"name": t("source.region_default", n=len(regions) + 1), "box": box})
            self.source_saved()
        RegionPicker(self.window.root, done,
                     monitor=self.profile["source"].get("screen", {}).get("monitor", 1))

    # ---------- горячие клавиши ----------

    def apply_hotkeys(self, wanted):
        """Занимает клавиши у Windows. Что не удалось — остаётся прежним.
        Возвращает ({имя: ошибка}, итоговые клавиши)."""
        old = dict(self.hotkey_names)
        errors = self.hotkey_service.start(self.global_hotkeys(wanted))
        final = dict(wanted)
        if errors:
            for name in errors:
                final[name] = old.get(name, DEFAULT_HOTKEYS.get(name, ""))
            self.hotkey_service.start(self.global_hotkeys(final))
        self.hotkey_names = final
        self.hotkey_errors = {}
        if self.window.info.cget("text").startswith(t("main.hotkey_busy").split("{")[0]):
            self.window.show_info(None)          # клавишу поменяли — подсказка больше не нужна
        self.window.set_compact_key(final["compact"], self.toggle_compact)
        self.window.buttons[0].config(text=t("main.reply_button", key=final["reply"]))
        self.window.buttons[1].config(text=t("main.phrases_button", key=final["phrases"]))
        self.profile["hotkeys"] = final
        save_profile(self.profile_path, self.profile)
        return errors, final

    def open_hotkey_settings(self):
        HotkeySettings(self.window.root, self.hotkey_names, self.apply_hotkeys)

    def worker(self):
        while self.running:
            # 0. Источник поменяли в настройках: создаём новый.
            if self.source_changed:
                self.source_changed = False
                self.stop_source(self.source)
                self.source = self.make_source()

            # 1. Ручной выбор языка: запоминаем и переводим заново
            #    уже показанные сообщения этого игрока.
            while not self.to_worker.empty():
                nick, lang = self.to_worker.get()
                self.core.set_manual_language(nick, lang)
                for old in self.history:
                    if old["nick"] == nick:
                        fresh = self.core.process(copy.deepcopy(old))
                        if not fresh.get("hidden"):
                            self.to_window.put(("replace", fresh))

            # 2. Новые сообщения из игры.
            for message in (self.source.read_new() if self.source else []):
                message["uid"] = self.next_uid
                self.next_uid += 1
                self.history.append(copy.deepcopy(message))
                self.history = self.history[-self.profile.get("max_messages", 30):]
                message = self.core.process(message)
                # Чёрный список «скрывать»: в окно не показываем, только считаем.
                self.to_window.put(("hidden" if message.get("hidden") else "add", message))

            # 3. Заранее переводим свои фразы на языки игроков этого боя,
            #    чтобы выбор из каталога шёл без задержки.
            for lang in self.core.known_languages() - self.pretranslated:
                self.pretranslated.add(lang)
                for text in phrases.all_texts(self.phrases):
                    try:
                        self.core.translate_reply(text, lang)
                    except translators.TranslateError:
                        self.pretranslated.discard(lang)  # попробуем позже
                        break

            self.to_window.put(("status", None))
            time.sleep(self.poll_seconds())

    # ---------- ответ и каталог фраз ----------

    def recipients(self):
        """Кому можно ответить: первым «Всем» (так окна F8 и F9 открываются каждый раз),
        потом последние написавшие (новые сверху). Язык «Всем» — самый частый язык боя,
        а если боя нет или языки примерно поровну — язык профиля."""
        default = self.profile.get("default_reply_language", "en")
        result = [{"nick": t("main.everyone"), "lang": self.core.reply_language(default)}]
        seen = set()
        for message in reversed(self.window.messages):
            nick = message["nick"]
            if message.get("own") or nick.lower() in seen:
                continue
            seen.add(nick.lower())
            lang = self.core.language_of(nick) or default
            result.append({"nick": nick, "lang": lang})
        return result

    def hotkey_pressed(self, name, previous_window):
        """Вызывается из потока горячих клавиш: передаём в окно через очередь."""
        if name == "read_once":
            if self.source is not None and hasattr(self.source, "read_once"):
                self.source.read_once()              # один снимок и перевод, окно не открываем
            return
        self.to_window.put(("hotkey", (name, previous_window)))

    def open_popup(self, kind, previous_window):
        if self.popup is not None:
            self.popup.close()
        self.return_to = previous_window
        if kind == "reply":
            self.popup = ReplyPopup(self.window.root, self.recipients(),
                                    self.translate_and_copy, self.popup_closed)
        else:
            self.popup = CatalogPopup(self.window.root, self.phrases, self.recipients(),
                                      self.core.my_language, self.translate_and_copy,
                                      self.popup_closed)
        # Делаем окно активным, чтобы оно получало нажатия клавиш.
        self.popup.top.update()
        hotkeys.bring_to_front(int(self.popup.top.wm_frame(), 16))
        self.popup.top.focus_force()

    def popup_closed(self):
        self.popup = None
        # Возвращаем фокус туда, где игрок был (обычно в игру).
        hotkeys.bring_to_front(self.return_to)
        self.return_to = None

    def translate_and_copy(self, text, lang, nick):
        """Переводит в фоне, потом кладёт в буфер обмена (в окне, через очередь)."""
        def job():
            try:
                translated = self.core.translate_reply(text, lang)
                self.to_window.put(("copy", (text, lang, nick, translated)))
            except translators.TranslateError as error:
                self.to_window.put(("copy_error", str(error)))
        threading.Thread(target=job, daemon=True).start()

    def copy_to_clipboard(self, text, lang, nick, translated):
        root = self.window.root
        root.clipboard_clear()
        root.clipboard_append(translated)
        root.update()  # чтобы буфер обновился сразу
        self.window.show_copied(nick, lang, text, translated)
        if self.popup is not None:
            self.popup.close()
        self.reply_number += 1           # номер ответа: старый обратный перевод не покажем
        if self.profile.get("back_translation"):
            self.start_back_translation(translated, lang, self.reply_number)

    def start_back_translation(self, translated, lang, number):
        """Обратный перевод ответа в фоне: как он звучит на нашем языке."""
        def job():
            try:
                back = self.core.back_translate(translated, lang)
            except translators.TranslateError as error:
                back = t("main.back_failed", error=error)
            if back:
                self.to_window.put(("back", (number, back)))
        threading.Thread(target=job, daemon=True).start()

    # ---------- меню ----------

    def output_menu(self):
        items = []
        for number, (x, y, width, height, primary) in enumerate(monitors.list_monitors(), start=1):
            label = t("main.monitor_primary" if primary else "main.monitor", n=number, size=f"{width}×{height}")
            items.append((label, lambda n=number: self.choose_monitor(n)))
        items.append(None)
        items.append((t("main.compact_exit") if self.window.compact
                      else t("main.compact", key=self.hotkey_names["compact"]), self.toggle_compact))
        items.append(None)
        items.append((t("main.phone_off") if self.phone.running
                      else t("main.phone_on"), self.toggle_phone))
        items.append(None)
        items.append((t("main.overlay_off") if self.overlay
                      else t("main.overlay_on"), self.toggle_overlay))
        items.append((t("main.overlay_setup"),
                      self.overlay.start_setup if self.overlay else None))
        return items

    def settings_menu(self):
        return [(t("main.source"), self.open_source_settings),
                (t("main.region"), self.open_region_picker
                 if self.profile["source"].get("type") == "screen" else None),
                (t("main.hotkeys"), self.open_hotkey_settings),
                (t("main.translator"), self.open_translator_settings),
                (t("main.phrases_editor"), self.open_editor),
                (t("main.slang"), self.open_slang_editor),
                (t("main.blacklist"), self.open_blacklist),
                None,
                (("☑ " if self.profile.get("back_translation") else "☐ ") + t("main.back_translation"), self.toggle_back_translation),
                (("☑ " if self.profile.get("mention", {}).get("enabled") else "☐ ") + t("main.mention"), self.toggle_mention),
                (t("main.mention_words"), self.edit_mention_words),
                None,
                (("☑ " if not titlebar.CUSTOM else "☐ ") + t("main.system_title"), self.toggle_system_title),
                (t("main.ui_language"), self.language_menu()),
                None,
                (("☑ " if updates.enabled(load_settings()) else "☐ ") + t("main.check_updates"),
                 self.toggle_updates),
            ] + ([(t("update.open", version=UPDATE["found"]["version"]), self.open_update)]
                 if UPDATE["found"] else []) + [
                (t("main.report"), self.report_problem),
                (t("main.about"), self.show_about),
                None,
                (t("main.open_settings"), lambda: os.startfile(paths.DATA)),
                (t("main.clear"), self.clear_all)]

    # ---------- обновления и отчёт об ошибке ----------

    def toggle_updates(self):
        settings = load_settings()
        settings["check_updates"] = not updates.enabled(settings)
        save_settings(settings)

    def start_update_check(self):
        """Один запрос к GitHub Releases в фоне (если не отключено). Ничего не скачивает."""
        if UPDATE["checked"] or not updates.enabled(load_settings()):
            return
        UPDATE["checked"] = True

        def job():
            found = updates.check()
            if found:
                self.to_window.put(("update", found))
        threading.Thread(target=job, daemon=True).start()

    def show_update(self, found):
        UPDATE["found"] = found
        self.window.show_info(t("update.available", version=found["version"]))
        self.window.info.bind("<Button-1>", lambda event: self.open_update())
        self.window.info.config(cursor="hand2")

    def open_update(self):
        import webbrowser
        if UPDATE["found"]:
            webbrowser.open(UPDATE["found"]["url"])

    def report_problem(self):
        """«Сообщить об ошибке»: показываем отчёт, игрок сам копирует и отправляет."""
        import bugreport
        report = bugreport.build(game=self.game, source_type=self.profile["source"].get("type", ""))
        bugreport.show(self.window.root, report)

    def show_about(self):
        """«О программе»: название, подзаголовок, версия, сборка, лицензия, страница на GitHub."""
        choice = dialogs.ask_choice(t("about.title"), about_text(),
                                    [("github", t("about.open_github")), ("ok", t("common.got_it"))],
                                    self.window.root)
        if choice == "github":
            import webbrowser
            webbrowser.open(f"https://github.com/{paths.REPO}")

    def language_menu(self):
        """Подменю «Язык интерфейса»: каждый язык своим названием."""
        items = []
        for code, name in ui.available().items():
            if code == ui.language():
                items.append(("● " + name, lambda: None))
            else:
                items.append(("    " + name, lambda c=code: self.choose_ui_language(c)))
        items.append(None)
        items.append((t("main.lang_folder"), self.open_language_folder))
        return items

    def choose_ui_language(self, code):
        """Новый язык интерфейса: запоминаем и открываем окно заново."""
        settings = load_settings()
        settings["ui_language"] = ui.set_language(code)
        save_settings(settings)
        self.switch_game(self.game)

    def open_language_folder(self):
        """Папка для своих файлов языка (%APPDATA%\\<APP_NAME>\\lang)."""
        os.makedirs(ui.user_folder(), exist_ok=True)
        os.startfile(ui.user_folder())

    def toggle_back_translation(self):
        self.profile["back_translation"] = not self.profile.get("back_translation", False)
        save_profile(self.profile_path, self.profile)
        if not self.profile["back_translation"]:
            self.window.show_back(None)

    def toggle_mention(self):
        """Подсветка обращений. Без ника в профиле спрашиваем ник; не ответили — выключено."""
        def ask_nick():
            return titlebar.ask_string(t("main.nick_title"), t("main.nick_ask"),
                                       parent=self.window.root)
        filters.toggle_mention(self.profile, ask_nick)
        self.core.set_my_nick(self.profile.get("my_nick", ""))
        save_profile(self.profile_path, self.profile)

    def edit_mention_words(self):
        mention = self.profile.setdefault("mention", {"enabled": False, "words": []})
        answer = titlebar.ask_string(
            t("main.mention_words_title"), t("main.mention_words_ask"),
            parent=self.window.root, initialvalue=", ".join(mention.get("words", [])))
        if answer is None:
            return
        mention["words"] = [w.strip() for w in answer.split(",") if w.strip()]
        save_profile(self.profile_path, self.profile)

    # ---------- чёрный список ----------

    def add_to_blacklist(self, message):
        """Правый щелчок по сообщению → «В чёрный список…»."""
        rule = ask_rule(self.window.root, message)
        if not rule:
            return
        filters.add_rule(self.profile, rule)
        save_profile(self.profile_path, self.profile)
        self.hide_shown([rule])

    def hide_shown(self, rules):
        """Уже показанные сообщения, которые теперь «скрывать», тоже прячем."""
        keep, hidden = [], []
        for shown in self.window.messages:
            (hidden if filters.blacklist_action(shown, rules) == "hide" else keep).append(shown)
        if hidden:
            self.window.messages = keep
            self.window.redraw()
            self.hidden_messages.extend(hidden)
            self.window.add_hidden(len(hidden))
            self.phone.update(self.window.messages)

    def open_blacklist(self):
        BlacklistEditor(self.window.root, self.profile.get("blacklist", []),
                        self.hidden_messages, self.blacklist_saved)

    def blacklist_saved(self, rules):
        self.profile["blacklist"] = rules
        save_profile(self.profile_path, self.profile)
        self.hide_shown(rules)

    def toggle_system_title(self):
        """Своя полоса заголовка или обычная системная. Окно сразу открывается заново."""
        titlebar.CUSTOM = not titlebar.CUSTOM
        settings = load_settings()
        settings["system_title"] = not titlebar.CUSTOM
        save_settings(settings)
        self.switch_game(self.game)

    def game_menu(self):
        items = []
        for game in paths.games():
            if game == self.game:
                items.append(("● " + game, lambda: None))
            else:
                items.append(("    " + game, lambda g=game: self.switch_game(g)))
        items.append(None)
        auto = load_settings().get("auto_game", False)
        items.append((("☑ " if auto else "☐ ") + t("main.auto_game"), self.toggle_auto_game))
        items.append(None)
        items.append((t("main.demo_off") if FAKE.running else t("main.demo_on"), self.toggle_fake))
        items.append(None)
        items.append((t("main.export", game=self.game), self.export_profile))
        items.append((t("main.import"), self.import_profile))
        items.append((t("main.open_profiles"), lambda: os.startfile(paths.PROFILES)))
        return items

    # ---------- экспорт и импорт профилей игр ----------

    def export_profile(self):
        target = filedialog.asksaveasfilename(
            parent=self.window.root, title=t("main.export_dialog"),
            defaultextension=profile_share.EXTENSION, initialfile=self.game + profile_share.EXTENSION,
            filetypes=[(t("main.profile_file"), "*" + profile_share.EXTENSION)])
        if not target:
            return
        try:
            profile = dict(self.profile)
            # У старых профилей нет поля "process": берём известное имя процесса игры.
            profile["process"] = profile.get("process") or DEFAULT_PROCESS.get(self.game, "")
            profile_share.export(profile, phrases.load(self.phrases_path),
                                 slang.load(self.slang_path), target, paths.VERSION)
        except (OSError, ValueError) as error:
            dialogs.show_text(t("main.export_title"), t("main.export_failed", error=error), self.window.root)
            return
        dialogs.show_text(t("main.export_title"), t("main.export_done", game=self.game, path=target),
                          self.window.root)

    def import_profile(self):
        path = filedialog.askopenfilename(
            parent=self.window.root, title=t("main.import_dialog"),
            filetypes=[(t("main.profile_file"), profile_share.PATTERNS), (t("common.all_files"), "*.*")])
        if not path:
            return
        self.window.show_info(t("main.import_checking"))
        dialogs.Busy(self.window.root, lambda: profile_share.read_package(path), self.import_checked)

    def restore_info(self):
        """Строка подсказки после временного сообщения: телефон или проблема с клавишами."""
        self.window.show_info(self.phone_info() if self.phone.running else None)
        self.show_hotkey_problem()

    def import_checked(self, package, error):
        self.restore_info()
        root = self.window.root
        if error is not None:
            reason = str(error) if isinstance(error, profile_share.ImportProblem) else t("main.program_error", error=error)
            dialogs.show_text(t("main.import_title"), t("main.import_failed", reason=reason), root)
            return
        summary = package["summary"]
        text = t("main.import_summary", game=summary["name"], source=summary["source"],
                 process=summary["process"] or t("main.not_set"),
                 phrases=summary["phrases"], slang=summary["slang"])
        if summary["name"] in paths.games():
            text += "\n\n" + t("main.import_exists", game=summary["name"],
                                new=profile_share.free_name(summary["name"], paths.games()))
            choices = [("replace", t("main.replace")), ("new", t("main.add_new")), ("cancel", t("common.cancel"))]
        else:
            choices = [("new", t("main.do_import")), ("cancel", t("common.cancel"))]
        mode = dialogs.ask_choice(t("main.import_title"), text, choices, root)
        if mode not in ("replace", "new"):
            return
        try:
            name = profile_share.install(package, mode)
        except (OSError, ValueError) as error:
            dialogs.show_text(t("main.import_title"), t("main.import_write_failed", error=error), root)
            return
        # Новая игра должна попасть в автовыбор (по имени процесса) сразу.
        self.watcher = processes.GameWatcher(game_processes())
        if name == self.game:
            self.switch_game(name)           # заменили открытую игру: окно откроется заново
        elif dialogs.ask_choice(t("main.import_title"), t("main.import_added", game=name),
                                [("yes", t("main.switch")), ("no", t("main.stay"))], root) == "yes":
            self.switch_game(name)

    def toggle_auto_game(self):
        settings = load_settings()
        settings["auto_game"] = not settings.get("auto_game", False)
        save_settings(settings)
        self.watcher = processes.GameWatcher(game_processes())
        if settings["auto_game"]:
            game = self.watcher.at_start(self.game)
            if game:
                self.switch_game(game)

    def watch_games(self):
        """Раз в 3 секунды: не запустилась ли другая игра (только список процессов)."""
        try:
            if load_settings().get("auto_game", False):
                game = self.watcher.check(self.game)
                if game:
                    self.switch_game(game)
                    return
        except Exception as error:
            print("Автовыбор игры:", error)
        self.watch_job = self.window.root.after(3000, self.watch_games)

    def switch_game(self, game):
        """Закрывает окно этой игры; главный цикл внизу откроет окно новой."""
        self.next_game = game
        self.close_window()

    def quit(self):
        self.next_game = None
        self.close_window()

    def close_window(self):
        """Закрывает окно, сначала отменив проверку очереди (иначе Tk ругается)."""
        self.running = False             # фоновый поток заканчивает работу сразу
        if self.queue_job:
            self.window.root.after_cancel(self.queue_job)
        if self.watch_job:
            self.window.root.after_cancel(self.watch_job)
        self.window.root.destroy()

    def tools_menu(self):
        busy = self.tool_running
        return [(t("tool.compare_translators"), None if busy else self.compare_translators),
                (t("tool.compare_ocr"), None if busy else self.compare_ocr)]

    def run_tool(self, title, job):
        self.tool_running = True
        ToolWindow(self.window.root, title, job, self.tool_finished)

    def tool_finished(self):
        self.tool_running = False

    def compare_translators(self):
        import compare_translators
        self.run_tool(t("tool.translators_title"), compare_translators.main)

    def compare_ocr(self):
        import compare_ocr
        folder = filedialog.askdirectory(parent=self.window.root,
                                         title=t("tool.ocr_folder"))
        if folder:
            self.run_tool(t("tool.ocr_title"), lambda out: compare_ocr.main(folder, out))

    def toggle_fake(self):
        """«Игра → Демо без игры»: выдуманный чат War Thunder с переводом."""
        root = self.window.root
        if self.window.info.cget("text") == demo_hint():
            self.window.show_info(None)        # подсказка больше не нужна
        if FAKE.running:
            FAKE.stop()
            self.show_status()
            return
        try:
            FAKE.start()
        except OSError as error:
            dialogs.show_text(t("main.demo_title"), t("main.demo_busy", error=error), root)
            return
        if self.profile["source"].get("type") != "war_thunder_localhost":
            # Демо — это выдуманный чат War Thunder: предлагаем переключиться.
            if "War Thunder" in paths.games() and self.game != "War Thunder" and dialogs.ask_choice(
                    t("main.demo_title"), t("main.demo_switch"),
                    [("yes", t("main.switch")), ("no", t("main.stay"))], root) == "yes":
                self.switch_game("War Thunder")
                return
            dialogs.show_text(t("main.demo_title"), t("main.demo_need_source"), root)
        self.show_status()

    def save_display(self):
        save_profile(self.profile_path, self.profile)

    def clear_all(self):
        self.window.clear()
        self.window.reset_hidden()   # счётчик скрытых — тоже заново
        self.hidden_messages = []
        self.core.clear_battle()     # новый бой: языковой фон заново
        self.phone.update([])

    # ---------- второй монитор и компактный режим ----------

    def choose_monitor(self, number):
        found = monitors.list_monitors()
        if 1 <= number <= len(found):
            self.window.move_to_monitor(found[number - 1][:4])
            self.display["monitor"] = number
            self.save_display()

    def toggle_compact(self):
        self.window.set_compact(not self.window.compact)
        self.display["compact"] = self.window.compact
        self.save_display()

    # ---------- телефон ----------

    def toggle_phone(self):
        if self.phone.running:
            self.phone.stop()
            self.window.show_info(None)
            self.window.show_qr(None)
            return
        settings = load_settings()
        if take_firewall_hint(settings):
            # Первое включение: Windows спросит про брандмауэр — объясняем заранее, что выбрать.
            save_settings(settings)
            dialogs.show_text(t("main.phone_title"), firewall_hint(), self.window.root)
        try:
            self.phone.start()
        except OSError as error:
            messagebox.showerror(t("main.phone_title"), t("main.phone_failed", error=error, port=self.phone.port))
            return
        self.phone.update(self.window.messages)
        self.window.show_info(self.phone_info())
        self.window.show_qr(qr_matrix(self.phone.link()))

    def phone_info(self):
        return t("main.phone_info", address=self.phone.address(), code=self.phone.code)

    def phone_state(self):
        """Что показать на странице телефона (вызывается из потока сервера)."""
        return {"overlay": self.overlay is not None, "compact": self.window.compact}

    def phone_action(self, action):
        """Проверенное действие со страницы. Сервер работает в своём потоке,
        поэтому передаём действие окну через очередь."""
        self.to_window.put(("phone", action))

    def do_phone_action(self, action):
        kind = action["action"]
        if kind == "language":
            self.language_chosen(action["nick"], action["lang"])
        elif kind == "clear":
            self.clear_all()
        elif kind == "overlay":
            # Предупреждение про правила игры игрок уже подтвердил на телефоне.
            if action["on"] and not self.overlay:
                self.start_overlay()
                # Заметная пометка на ПК: оверлей включили не отсюда.
                self.window.show_banner(True, self.stop_overlay)
            elif not action["on"] and self.overlay:
                self.stop_overlay()
        elif kind == "compact":
            if action["on"] != self.window.compact:
                self.toggle_compact()

    # ---------- оверлей ----------

    def overlay_rules(self):
        """Правила этой игры про окна поверх игры (для предупреждения)."""
        rules = self.profile.get("overlay_warning")
        if rules:
            return rules
        return t(DEFAULT_OVERLAY_RULES[self.game]) if self.game in DEFAULT_OVERLAY_RULES else ""

    def stop_overlay(self):
        self.window.show_banner(False)   # полоса пропадает при любом выключении
        if not self.overlay:
            return                       # оверлей уже выключен
        self.overlay.destroy()
        self.overlay = None
        self.display.setdefault("overlay", {})["enabled"] = False
        self.save_display()

    def toggle_overlay(self):
        if self.overlay:
            self.stop_overlay()
            return
        agreed = messagebox.askyesno(t("main.overlay_title"),
                                     phone_server.overlay_warning(self.overlay_rules()))
        if agreed:
            self.start_overlay()

    def start_overlay(self):
        settings = self.display.setdefault("overlay", {})
        settings["enabled"] = True
        self.save_display()
        self.overlay = Overlay(self.window.root, settings, self.overlay_moved)

    def overlay_moved(self, x, y, width, height):
        self.display["overlay"].update(x=x, y=y, width=width, height=height)
        self.save_display()

    # ---------- редакторы ----------

    def open_editor(self):
        PhrasesEditor(self.window.root, self.phrases_path, self.phrases_saved)

    def phrases_saved(self, items):
        self.phrases = items
        self.pretranslated = set()   # переведём новые фразы заново

    def open_translator_settings(self):
        TranslatorSettings(self.window.root, self.profile, self.translator_saved)

    def translator_saved(self):
        translators.configure(self.profile)
        save_profile(self.profile_path, self.profile)
        self.pretranslated = set()   # фразы переведём заново новым переводчиком

    def load_slang(self):
        """Общий словарь + словарь игры -> один словарь для перевода и подсказок ИИ."""
        self.core.slang = slang.combine(slang.load(self.common_slang_path), slang.load(self.slang_path))
        translators.settings.slang = self.core.slang

    def open_slang_editor(self):
        SlangEditor(self.window.root, game_slang_dictionaries(), self.slang_saved, select=self.game)

    def slang_saved(self, items=None):
        self.load_slang()            # действует для новых сообщений
        translators.clear_cache()    # старые переводы могли быть сделаны без этого сленга

    def add_slang_from_message(self, message):
        """Правый щелчок по сообщению → «Добавить в словарь сленга…»."""
        root = self.window.root
        text = message["text"].strip()
        abbreviation = titlebar.ask_string(
            t("main.add_slang_title"), t("main.add_slang_abbr"),
            parent=root, initialvalue=text if len(text) <= 30 else "")
        if not abbreviation or not abbreviation.strip():
            return
        abbreviation = abbreviation.strip()
        items = slang.load(self.slang_path)
        meaning = titlebar.ask_string(
            t("main.add_slang_title"), t("main.add_slang_meaning", abbr=abbreviation),
            parent=root, initialvalue=items.get(abbreviation, ""))
        if not meaning or not meaning.strip():
            return
        items[abbreviation] = meaning.strip()
        slang.save(self.slang_path, items)
        self.slang_saved(items)

    # ---------- окно ----------

    def check_queue(self):
        """Раз в 100 мс забирает готовые события из очереди и показывает их."""
        while not self.to_window.empty():
            kind, data = self.to_window.get()
            if kind == "add":
                self.window.add_message(data)
                if self.overlay:
                    self.overlay.add(data)
                self.phone.update(self.window.messages)
            elif kind == "replace":
                self.window.replace_message(data)
                if self.overlay:
                    self.overlay.replace(data)
                self.phone.update(self.window.messages)
            elif kind == "status":
                self.show_status(data)
            elif kind == "hotkey":
                self.open_popup(*data)
            elif kind == "copy":
                self.copy_to_clipboard(*data)
            elif kind == "phone":
                self.do_phone_action(data)
            elif kind == "hidden":
                self.hidden_messages.append(data)
                self.hidden_messages = self.hidden_messages[-100:]
                self.window.add_hidden()
            elif kind == "back":
                number, back = data
                # Пока переводили, игрок мог отправить другой ответ: старый не показываем.
                if self.profile.get("back_translation") and number == self.reply_number:
                    self.window.show_back(back)
            elif kind == "update":
                self.show_update(data)
            elif kind == "copy_error":
                if self.popup is not None:
                    self.popup.show_error(data)
        self.queue_job = self.window.root.after(100, self.check_queue)

    def show_status(self, _=None):
        keys = t("status.keys", reply=self.hotkey_names.get("reply"), phrases=self.hotkey_names.get("phrases"))
        if self.hotkey_errors:
            keys = t("status.key_errors", errors="; ".join(self.hotkey_errors.values()))
        source = self.source
        if source is None:
            text = t("status.source_off") + " · " + keys
        elif hasattr(source, "describe"):
            text = source.describe() + " · " + keys
        elif source.connected:
            text = t("status.connected") + " · " + keys
        else:
            text = t("status.waiting") + " · " + keys
        if FAKE.running:
            text = t("status.demo") + " · " + text
        self.window.set_status(text)
        # Точка в полосе заголовка: зелёная, когда игра на связи (или чат найден на экране).
        connected = bool(source is not None and getattr(source, "connected", False))
        self.window.titlebar.set_connected(
            connected, (t("status.chat_found") if connected else t("status.chat_not_found"))
            if source is not None and self.profile["source"].get("type") == "screen" else None)

    def run(self):
        self.window.set_compact_key(self.hotkey_names["compact"], self.toggle_compact)
        self.confirm_screen_source()
        self.hotkey_errors = self.hotkey_service.start(self.global_hotkeys())
        self.show_hotkey_problem()
        # Первый запуск: один раз подсказываем про демо (флаг в settings.json).
        settings = load_settings()
        if not self.hotkey_errors and take_demo_hint(settings):
            save_settings(settings)
            self.window.show_info(demo_hint())
        self.source = self.make_source()
        # Автовыбор игры по запущенному процессу (если включён в меню «Игра»).
        self.watcher = processes.GameWatcher(game_processes())
        if load_settings().get("auto_game", False):
            game = self.watcher.at_start(self.game)
            if game:
                self.window.root.after(200, lambda: self.switch_game(game))
        self.watch_job = self.window.root.after(3000, self.watch_games)
        threading.Thread(target=self.worker, daemon=True).start()
        self.start_update_check()
        self.queue_job = self.window.root.after(100, self.check_queue)

        # Восстанавливаем вывод с прошлого раза (кроме телефона).
        if self.display.get("monitor"):
            self.window.root.after(300, lambda: self.choose_monitor(self.display["monitor"]))
        if self.display.get("compact"):
            self.window.set_compact(True)
        if self.display.get("overlay", {}).get("enabled"):
            self.window.root.after(500, self.start_overlay)

        self.window.run()
        # Окно закрыто (выход или смена игры): всё останавливаем.
        self.running = False
        self.stop_source(self.source)
        translators.save_cache(force=True)
        self.phone.stop()
        self.hotkey_service.stop()
        return self.next_game


def main():
    # Чёткий текст на экранах с масштабом больше 100% (только Windows).
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    paths.prepare()                      # %APPDATA%\<APP_NAME> и профили по умолчанию
    if getattr(sys, "frozen", False):
        # У собранной программы нет терминала: ошибки пишем в журнал.
        # Журнал (paths.LOG_NAME) с ограничением размера: 2 МБ и 3 старые копии (logs.py).
        log = logs.RotatingLog(os.path.join(paths.LOGS, paths.LOG_NAME))
        sys.stdout = sys.stderr = log
        print(time.strftime("\n=== %Y-%m-%d %H:%M:%S запуск ") + paths.APP_NAME + " " + paths.VERSION)

    titlebar.prepare_process()           # свой значок на панели задач
    settings = load_settings()
    # Язык интерфейса: выбранный раньше, у старых пользователей — русский, иначе — язык Windows.
    language = ui.set_language(ui.initial_language(settings))
    if settings.get("ui_language") != language:
        settings["ui_language"] = language
        save_settings(settings)
    titlebar.CUSTOM = not settings.get("system_title", False)
    known = paths.games()
    game = settings.get("game") if settings.get("game") in known else next(iter(known), "War Thunder")
    while game:
        settings = load_settings()       # заново: меню могло поменять настройки
        settings["game"] = game
        save_settings(settings)
        path = paths.profile_path(game)
        game = App(game, load_profile(path), path).run()
    FAKE.stop()


if __name__ == "__main__":
    # Проверка шаблонов строк идёт в отдельном процессе (regex_check.py);
    # у собранной программы этот процесс запускается через ту же программу.
    multiprocessing.freeze_support()
    if os.environ.get(paths.env("SELFTEST_PATTERN")):
        # Служебная проверка сборки: работает ли проверка шаблонов в собранной программе.
        import regex_check
        with open(os.environ[paths.env("SELFTEST_OUT")], "w", encoding="utf-8") as out:
            out.write(repr(regex_check.check(os.environ[paths.env("SELFTEST_PATTERN")])))
        sys.exit(0)
    if os.environ.get(paths.env("SELFTEST_LANG")):
        # Служебная проверка сборки: есть ли в собранной программе языки интерфейса (окон не открывает).
        import ui
        found = {"available": ui.available(), "set": ui.set_language(os.environ[paths.env("SELFTEST_LANG")]),
                 "save": ui.t("common.save")}
        with open(os.environ[paths.env("SELFTEST_OUT")], "w", encoding="utf-8") as out:
            json.dump(found, out, ensure_ascii=False)
        sys.exit(0)
    main()
