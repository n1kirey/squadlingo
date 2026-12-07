# Окно «Настройки → Источник чата…»: откуда брать сообщения.
#   - Локальный адрес игры (War Thunder, 127.0.0.1:8111);
#   - Экран (OCR): снимки экрана и распознавание текста;
#   - Лог-файл: игра или программа пишет чат в текстовый файл.
# Для экрана есть кнопка «Проверить область»: снимок, распознанные строки
# и то, как каждая разделилась на ник и текст (или почему пропущена).

import os
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from PIL import ImageDraw, ImageTk

import regex_check
import source_log
import source_screen
from dialogs import Busy
import theme
import titlebar
from region_picker import RegionPicker, grab_screen
from ui import t

# Вид строки -> ключ надписи в lang/ui_*.json: area.kind_<вид>.
KINDS = ["message", "continuation", "system", "time", "anchor", "orphan"]
KIND_COLORS = {"message": "#5b9cf5", "continuation": "#6fcf97", "system": "#e0b050",
               "time": "#e0b050", "anchor": "#8b919c", "orphan": "#f07a6e"}


class SourceSettings:
    def __init__(self, root, profile, on_saved):
        """on_saved() вызывается после «Сохранить» (профиль уже изменён)."""
        self.root = root
        self.profile = profile
        self.on_saved = on_saved
        source = profile["source"]
        self.screen = source_screen.settings_with_defaults(source.get("screen", {}))
        self.log = source_log.settings_with_defaults(source.get("log", {}))
        self.regions = [dict(r) for r in self.screen["regions"]]
        has_local = bool(source.get("url"))

        self.top = tk.Toplevel(root)
        self.top.title(t("source.title"))
        self.top.resizable(False, False)
        self.titlebar = titlebar.decorate(self.top, minimize=False, maximize=False)
        self.content = self.titlebar.body

        tk.Label(self.content, text=t("source.where"), font=theme.font(10, bold=True)
                 ).pack(anchor="w", padx=12, pady=(12, 4))
        self.kind = tk.StringVar(value=source.get("type", "screen"))
        local = tk.Radiobutton(self.content, value="war_thunder_localhost", variable=self.kind,
                               text=t("source.local", url=source.get("url") or t("source.no_local")))
        local.pack(anchor="w", padx=16)
        if not has_local:
            local.config(state="disabled")
        tk.Radiobutton(self.content, value="screen", variable=self.kind,
                       text=t("source.screen")).pack(anchor="w", padx=16)
        tk.Radiobutton(self.content, value="log_file", variable=self.kind,
                       text=t("source.log")).pack(anchor="w", padx=16)

        # ---------- экран ----------
        frame = tk.LabelFrame(self.content, text=t("source.screen_frame"))
        frame.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(frame, text=t("source.ocr_lang")).grid(row=0, column=0, sticky="w", padx=6, pady=4)
        self.lang = ttk.Combobox(frame, state="readonly", width=34,
                                 values=[source_screen.ocr_lang_name(c) for c in source_screen.OCR_LANGS])
        self.lang.set(source_screen.ocr_lang_name(self.screen["ocr_lang"]))
        self.lang.grid(row=0, column=1, columnspan=2, sticky="w", pady=4)

        self.use_anchor = tk.BooleanVar(value=self.screen["use_anchor"])
        tk.Checkbutton(frame, text=t("source.use_anchor"), variable=self.use_anchor
                       ).grid(row=1, column=0, sticky="w", padx=6)
        self.anchor = tk.Entry(frame, width=30)
        self.anchor.insert(0, self.screen["anchor_text"])
        self.anchor.grid(row=1, column=1, columnspan=2, sticky="w", pady=4)

        tk.Label(frame, text=t("source.regions")).grid(row=2, column=0, sticky="nw", padx=6, pady=4)
        self.region_list = tk.Listbox(frame, height=3, width=36, bg=theme.SURFACE, fg=theme.TEXT,
                                      relief="flat", highlightthickness=0)
        self.region_list.grid(row=2, column=1, columnspan=2, sticky="w", pady=4)
        buttons = tk.Frame(frame)
        buttons.grid(row=3, column=1, columnspan=2, sticky="w")
        tk.Button(buttons, text=t("source.select_mouse"), command=self.add_region).pack(side="left")
        tk.Button(buttons, text=t("common.delete"), command=self.remove_region).pack(side="left", padx=6)
        tk.Button(buttons, text=t("source.check_area"), command=self.check_area).pack(side="left")

        tk.Label(frame, text=t("source.read_mode")).grid(row=4, column=0, sticky="w", padx=6, pady=(8, 2))
        self.read_mode = tk.StringVar(value=self.screen["read_mode"])
        modes = tk.Frame(frame)
        modes.grid(row=4, column=1, columnspan=2, sticky="w", pady=(8, 2))
        tk.Radiobutton(modes, text=t("source.always"), value="always", variable=self.read_mode).pack(side="left")
        tk.Radiobutton(modes, text=t("source.by_hotkey"), value="hotkey",
                       variable=self.read_mode).pack(side="left", padx=8)

        tk.Label(frame, text=t("source.threads")).grid(row=5, column=0, sticky="w", padx=6, pady=2)
        self.threads = ttk.Combobox(frame, state="readonly", width=6, values=["1", "2", "3", "4", "6", "8"])
        self.threads.set(str(self.screen["threads"]))
        self.threads.grid(row=5, column=1, sticky="w", pady=2)
        tk.Label(frame, fg=theme.MUTED, justify="left", wraplength=700, text=t("source.ocr_hint")).grid(row=6, column=0, columnspan=3, sticky="w", padx=6, pady=6)
        self.fill_regions()

        # ---------- лог-файл ----------
        log = tk.LabelFrame(self.content, text=t("source.log_frame"))
        log.pack(fill="x", padx=12, pady=4)
        tk.Label(log, text=t("source.file")).grid(row=0, column=0, sticky="w", padx=6, pady=4)
        self.log_path = tk.Entry(log, width=48)
        self.log_path.insert(0, self.log["path"])
        self.log_path.grid(row=0, column=1, sticky="w", pady=4)
        tk.Button(log, text=t("source.choose"), command=self.choose_log).grid(row=0, column=2, padx=6)
        tk.Label(log, text=t("source.encoding")).grid(row=1, column=0, sticky="w", padx=6, pady=4)
        self.log_encoding = ttk.Combobox(log, width=12, values=source_log.ENCODINGS)
        self.log_encoding.set(self.log["encoding"])
        self.log_encoding.grid(row=1, column=1, sticky="w", pady=4)
        tk.Label(log, text=t("source.pattern")).grid(row=2, column=0, sticky="w", padx=6, pady=4)
        self.log_pattern = tk.Entry(log, width=48)
        self.log_pattern.insert(0, self.log["line_pattern"])
        self.log_pattern.grid(row=2, column=1, columnspan=2, sticky="w", pady=4)
        tk.Label(log, fg=theme.MUTED, justify="left", wraplength=700, text=t("source.log_hint")).grid(row=3, column=0, columnspan=3,
                                                                  sticky="w", padx=6, pady=6)
        self.error = tk.Label(self.content, fg=theme.ERROR, text="")
        self.error.pack(anchor="w", padx=12)

        bottom = tk.Frame(self.content)
        bottom.pack(fill="x", padx=12, pady=(0, 12))
        self.save_button = tk.Button(bottom, text=t("common.save"), command=self.save)
        self.save_button.pack(side="right")
        tk.Button(bottom, text=t("common.cancel"), command=self.top.destroy).pack(side="right", padx=6)

    # ---------- области ----------

    def fill_regions(self):
        self.region_list.delete(0, "end")
        for region in self.regions:
            left, top, right, bottom = region["box"]
            self.region_list.insert("end", f"{region['name']}: {int(left*100)}–{int(right*100)}% × "
                                           f"{int(top*100)}–{int(bottom*100)}%")

    def add_region(self):
        def done(box):
            name = titlebar.ask_string(t("source.region_title"), t("source.region_ask"),
                                       parent=self.top) or t("source.region_default", n=len(self.regions) + 1)
            self.regions.append({"name": name.strip(), "box": box})
            self.fill_regions()
            self.top.deiconify()
        self.top.withdraw()
        # При отмене (Esc, маленькая рамка) окно настроек тоже возвращается.
        RegionPicker(self.root, done, monitor=self.screen["monitor"],
                     on_cancel=lambda: self.top.winfo_exists() and self.top.deiconify())

    def remove_region(self):
        selected = self.region_list.curselection()
        if selected:
            del self.regions[selected[0]]
            self.fill_regions()

    def current_screen(self):
        """Настройки экрана так, как они сейчас в окне (ещё не сохранены)."""
        lang_code = next((code for code in source_screen.OCR_LANGS
                          if source_screen.ocr_lang_name(code) == self.lang.get()), "cyrillic")
        screen = dict(self.profile["source"].get("screen", {}))
        screen.update(ocr_lang=lang_code, use_anchor=self.use_anchor.get(),
                      anchor_text=self.anchor.get().strip() or "ОТКРЫТЬ ЧАТ", regions=self.regions,
                      read_mode=self.read_mode.get(), threads=int(self.threads.get() or 2))
        return screen

    # ---------- «Проверить область» ----------

    def check_area(self):
        """Через 3 секунды снимок экрана (успейте переключиться в игру) и разбор."""
        settings = self.current_screen()
        note = tk.Toplevel(self.root)
        note.overrideredirect(True)
        note.attributes("-topmost", True)
        label = tk.Label(note, font=theme.font(14, bold=True), padx=20, pady=14,
                         bg=theme.SURFACE, fg=theme.TEXT)
        label.pack()
        note.geometry("+40+40")
        self.top.withdraw()

        def countdown(seconds):
            if seconds > 0:
                label.config(text=t("picker.countdown", n=seconds))
                note.after(1000, lambda: countdown(seconds - 1))
                return
            note.destroy()
            self.root.after(150, shoot)

        def shoot():
            image, _ = grab_screen(settings.get("monitor", 1))
            self.top.deiconify()
            AreaCheck(self.root, image, settings)
        countdown(3)

    def choose_log(self):
        path = filedialog.askopenfilename(parent=self.top, title=t("source.log_dialog"),
                                          filetypes=[(t("source.text_logs"), "*.txt *.log"),
                                                     (t("common.all_files"), "*.*")])
        if path:
            self.log_path.delete(0, "end")
            self.log_path.insert(0, os.path.normpath(path))

    # ---------- сохранить ----------

    def save(self):
        """Шаблон строки сначала проверяем (ошибки и «зависание», см. regex_check),
        проверка идёт в фоне. Шаблон по умолчанию проверять не нужно."""
        pattern = self.log_pattern.get().strip() or source_log.DEFAULTS["line_pattern"]
        if pattern == source_log.DEFAULTS["line_pattern"]:
            self.finish_save(pattern, None, None)
            return
        self.error.config(text=t("source.checking_pattern"), fg=theme.MUTED)
        self.save_button.config(state="disabled")
        Busy(self.root, lambda: regex_check.check(pattern),
             lambda reason, error: self.finish_save(pattern, reason, error))

    def finish_save(self, pattern, reason, error):
        if not self.top.winfo_exists():
            return                         # окно закрыли, пока шла проверка
        self.save_button.config(state="normal")
        if error is not None or reason:
            self.error.config(text=t("source.bad_pattern", error=reason or error), fg=theme.ERROR)
            return
        self.profile["source"]["screen"] = self.current_screen()
        log = dict(self.profile["source"].get("log", {}))
        log.update(path=self.log_path.get().strip(), encoding=self.log_encoding.get().strip() or "utf-8",
                   line_pattern=pattern)
        self.profile["source"]["log"] = log
        self.profile["source"]["type"] = self.kind.get()
        self.on_saved()
        self.top.destroy()


class AreaCheck:
    """Окно «Проверить область»: картинка области с рамками строк и разбор строк."""

    def __init__(self, root, screen, settings):
        self.top = tk.Toplevel(root)
        self.top.title(t("area.title"))
        self.titlebar = titlebar.decorate(self.top)
        content = self.titlebar.body
        self.top.geometry(theme.size(self.top, 900, 700))
        self.text = tk.Text(content, wrap="word", relief="flat", padx=10, pady=8)
        scroll = tk.Scrollbar(content, command=self.text.yview)
        self.text.config(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(fill="both", expand=True)
        for kind, color in KIND_COLORS.items():
            self.text.tag_config(kind, foreground=color)
        self.text.tag_config("head", font=theme.font(11, bold=True))
        self.text.insert("end", t("area.recognizing") + "\n")
        self.images = []
        threading.Thread(target=self.work, args=(screen, settings), daemon=True).start()

    def work(self, screen, settings):
        source = source_screen.ScreenSource({"screen": settings}, grab=lambda: screen)
        try:
            source.load_engine()
            if source.engine is None:
                raise RuntimeError(source.status)
            boxes = source.chat_boxes(screen)
            results = [(name, screen.crop(box), source.analyze(screen.crop(box))) for name, box in boxes.items()]
        except Exception as error:
            self.top.after(0, lambda: self.show_error(str(error)))
            return
        self.top.after(0, lambda: self.show(results, settings))

    def show_error(self, text):
        self.text.delete("1.0", "end")
        self.text.insert("end", t("area.failed", error=text))

    def show(self, results, settings):
        self.text.delete("1.0", "end")
        if not results:
            self.text.insert("end", t("area.not_found") + " " + (
                t("area.anchor_missing", anchor=settings.get("anchor_text", "ОТКРЫТЬ ЧАТ")) + " "
                if settings.get("use_anchor") else "") + t("area.set_region") + "\n")
            return
        for name, area, rows in results:
            self.text.insert("end", t("area.region", name=name, n=len(rows)) + "\n", "head")
            picture = area.convert("RGB")
            draw = ImageDraw.Draw(picture)
            for row in rows:
                draw.rectangle(row["box"], outline=KIND_COLORS[row["kind"]], width=2)
            picture.thumbnail((840, 600))
            photo = ImageTk.PhotoImage(picture)
            self.images.append(photo)
            self.text.image_create("end", image=photo)
            self.text.insert("end", "\n\n")
            for row in rows:
                if row["kind"] == "message":
                    line = t("area.message_line", nick=row["nick"], text=row["message"])
                else:
                    line = f"«{row['text']}» — {t('area.kind_' + row['kind'])}"
                self.text.insert("end", "■ ", row["kind"])
                self.text.insert("end", line + "   " + t("area.confidence", n=f"{row['score']:.0%}") + "\n")
            self.text.insert("end", "\n")
        self.text.config(state="disabled")
