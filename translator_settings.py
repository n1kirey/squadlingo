# Окно «Настройки → Переводчик…».
#
#   Слева — цепочка переводчиков: сверху вниз, при ошибке берётся следующий.
#           Порядок меняется кнопками «Выше» / «Ниже», включение — флажком справа.
#   Справа — поля выбранного переводчика (адрес, модель, регион, ключ, дневной лимит)
#           и кнопка «Проверить» с понятной причиной ошибки.
#   Внизу  — языки, которые не переводить (показывать как есть).
#
# Настройки общие для всех игр. Ключи хранятся зашифрованными (keystore.py),
# в окне показываются звёздочками.

import copy
import threading
import tkinter as tk
from tkinter import ttk

import keystore
import languages
import theme
import titlebar
import translator_openai
import translators
from ui import t

FIELD_KEYS = {"address": "translator.address", "model": "translator.model", "region": "translator.region"}
CONTEXT_NUMBERS = ["1", "2", "3", "4", "5"]


def context_choices():
    return [t("translator.context_off")] + CONTEXT_NUMBERS


class TranslatorSettings:
    def __init__(self, root, profile, on_saved):
        """on_saved() вызывается после «Сохранить» (настройки уже записаны)."""
        self.on_saved = on_saved
        self.config = copy.deepcopy(translators.settings.config)
        self.keys = {}                  # переводчик -> ключ, который ввели в этом окне
        self.current = None             # выбранный переводчик
        self.usage = translators.usage_today()

        self.top = tk.Toplevel(root)
        self.top.title(t("translator.title"))
        self.top.resizable(False, False)
        self.titlebar = titlebar.decorate(self.top, minimize=False, maximize=False)
        self.content = self.titlebar.body

        main = tk.Frame(self.content)
        main.pack(fill="both", padx=12, pady=(12, 4))

        # ---------- цепочка ----------
        left = tk.Frame(main)
        left.pack(side="left", fill="y")
        tk.Label(left, text=t("translator.chain"), font=theme.font(10, bold=True)).pack(anchor="w")
        self.listbox = tk.Listbox(left, height=9, width=46, activestyle="none", exportselection=False,
                                  bg=theme.SURFACE, fg=theme.TEXT, relief="flat")
        self.listbox.pack(fill="y", pady=4)
        self.listbox.bind("<<ListboxSelect>>", lambda event: self.select())
        row = tk.Frame(left)
        row.pack(fill="x")
        tk.Button(row, text=t("common.up"), command=lambda: self.move(-1)).pack(side="left")
        tk.Button(row, text=t("common.down"), command=lambda: self.move(1)).pack(side="left", padx=6)
        tk.Label(left, fg=theme.MUTED, justify="left", wraplength=300,
                 text=t("translator.chain_hint")).pack(anchor="w", pady=8)

        # ---------- поля выбранного переводчика ----------
        self.right = tk.Frame(main)
        self.right.pack(side="left", fill="both", expand=True, padx=(16, 0))
        self.title = tk.Label(self.right, font=theme.font(11, bold=True), anchor="w")
        self.title.grid(row=0, column=0, columnspan=3, sticky="w")
        self.enabled = tk.BooleanVar()
        tk.Checkbutton(self.right, text=t("translator.enabled"), variable=self.enabled,
                       command=self.toggle_enabled).grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 6))

        self.entries = {}
        self.field_rows = {}
        for number, field in enumerate(("address", "model", "region"), start=2):
            label = tk.Label(self.right, text=t(FIELD_KEYS[field]))
            entry = tk.Entry(self.right, width=38)
            self.entries[field] = entry
            self.field_rows[field] = (number, label, entry)

        self.key_row = 5
        self.key_label = tk.Label(self.right, text=t("translator.key"))
        self.key_entry = tk.Entry(self.right, width=38, show="*")
        self.show_key = tk.BooleanVar()
        self.show_key_button = tk.Checkbutton(self.right, text=t("translator.show"), variable=self.show_key,
                                              command=lambda: self.key_entry.config(
                                                  show="" if self.show_key.get() else "*"))

        self.limit_label = tk.Label(self.right, text=t("translator.limit"))
        self.limit_entry = tk.Entry(self.right, width=12)
        self.usage_label = tk.Label(self.right, fg=theme.MUTED)

        self.context_label = tk.Label(self.right, text=t("translator.context"))
        self.context = ttk.Combobox(self.right, state="readonly", width=12, values=context_choices())
        self.short = tk.BooleanVar()
        self.short_check = tk.Checkbutton(self.right, text=t("translator.short"), variable=self.short)

        self.note = tk.Label(self.right, fg=theme.MUTED, justify="left", wraplength=420, anchor="w")
        self.check_button = tk.Button(self.right, text=t("translator.check"), command=self.check)
        self.check_result = tk.Label(self.right, text="", justify="left", wraplength=420, anchor="w")

        # ---------- языки без перевода ----------
        frame = tk.LabelFrame(self.content, text=t("translator.skip"))
        frame.pack(fill="x", padx=12, pady=8)
        self.skip = {}
        for number, (code, (label, _)) in enumerate(languages.LANGUAGES.items()):
            variable = tk.BooleanVar(value=code in self.config.get("skip_languages", []))
            tk.Checkbutton(frame, text=f"{label} {languages.name(code)}", variable=variable).grid(
                row=number // 4, column=number % 4, sticky="w", padx=6)
            self.skip[code] = variable
        tk.Label(frame, fg=theme.MUTED, wraplength=640, justify="left", text=t("translator.skip_hint")
                 ).grid(row=10, column=0, columnspan=4, sticky="w", padx=6, pady=(2, 4))

        buttons = tk.Frame(self.content)
        buttons.pack(fill="x", padx=12, pady=(0, 12))
        tk.Button(buttons, text=t("common.save"), command=self.save).pack(side="right")
        tk.Button(buttons, text=t("common.cancel"), command=self.top.destroy).pack(side="right", padx=6)

        self.fill_list()
        self.listbox.selection_set(self.config["order"].index("openai"))
        self.select()
        # Размер окна по самому большому набору полей (у ИИ), чтобы окно не прыгало.
        self.top.update_idletasks()
        self.top.geometry(f"{self.top.winfo_reqwidth()}x{self.top.winfo_reqheight()}")
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(0)
        self.select()

    # ---------- список ----------

    def fill_list(self):
        selected = self.current
        self.listbox.delete(0, "end")
        for name in self.config["order"]:
            mark = "✓ " if self.config["enabled"].get(name) else "    "
            self.listbox.insert("end", mark + translators.ENGINES[name].title)
        if selected in self.config["order"]:
            index = self.config["order"].index(selected)
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(index)

    def move(self, step):
        if self.current is None:
            return
        order = self.config["order"]
        index = order.index(self.current)
        other = index + step
        if 0 <= other < len(order):
            order[index], order[other] = order[other], order[index]
            self.fill_list()

    def toggle_enabled(self):
        self.config["enabled"][self.current] = self.enabled.get()
        self.fill_list()

    # ---------- поля ----------

    def select(self):
        chosen = self.listbox.curselection()
        if not chosen:
            return
        self.store_fields()
        self.current = self.config["order"][chosen[0]]
        engine = translators.ENGINES[self.current]
        options = self.config["options"].get(self.current, {})
        self.title.config(text=engine.title)
        self.enabled.set(bool(self.config["enabled"].get(self.current)))

        for field, (row, label, entry) in self.field_rows.items():
            if field in engine.fields:
                label.grid(row=row, column=0, sticky="w", pady=2)
                entry.grid(row=row, column=1, columnspan=2, sticky="w", pady=2)
                entry.delete(0, "end")
                entry.insert(0, options.get(field, ""))
            else:
                label.grid_remove()
                entry.grid_remove()

        has_key = engine.needs_key or engine.key_optional
        for widget in (self.key_label, self.key_entry, self.show_key_button):
            widget.grid_remove()
        if has_key:
            self.key_label.config(text=t("translator.key") if engine.needs_key else t("translator.key_optional"))
            self.key_label.grid(row=self.key_row, column=0, sticky="w", pady=2)
            self.key_entry.grid(row=self.key_row, column=1, sticky="w", pady=2)
            self.show_key_button.grid(row=self.key_row, column=2, sticky="w")
            self.key_entry.delete(0, "end")
            key = self.keys.get(self.current)
            self.key_entry.insert(0, key if key is not None else keystore.get(self.current))
            self.show_key.set(False)
            self.key_entry.config(show="*")

        for widget in (self.limit_label, self.limit_entry, self.usage_label):
            widget.grid_remove()
        if not engine.free:
            self.limit_label.grid(row=6, column=0, sticky="w", pady=2)
            self.limit_entry.grid(row=6, column=1, sticky="w", pady=2)
            self.limit_entry.delete(0, "end")
            self.limit_entry.insert(0, str(self.config["limits"].get(self.current, 0) or 0))
            self.usage_label.config(text=t("translator.usage", n=self.usage.get(self.current, 0)))
            self.usage_label.grid(row=7, column=0, columnspan=3, sticky="w")

        for widget in (self.context_label, self.context, self.short_check):
            widget.grid_remove()
        if self.current == "openai":
            self.context_label.grid(row=8, column=0, sticky="w", pady=(6, 2))
            self.context.grid(row=8, column=1, sticky="w", pady=(6, 2))
            self.context.set(context_choices()[max(0, min(5, int(options.get("context", 0) or 0)))])
            self.short.set(bool(options.get("short")))
            self.short_check.grid(row=9, column=0, columnspan=3, sticky="w")

        self.note.config(text=engine.note or (t("translator.free_note") if engine.free else ""))
        self.note.grid(row=10, column=0, columnspan=3, sticky="w", pady=(8, 4))
        self.check_button.grid(row=11, column=0, sticky="w", pady=4)
        self.check_result.config(text="")
        self.check_result.grid(row=11, column=1, columnspan=2, sticky="w")

    def store_fields(self):
        """Запоминает введённое для текущего переводчика (до «Сохранить» — только в окне)."""
        if self.current is None:
            return
        engine = translators.ENGINES[self.current]
        options = self.config["options"].setdefault(self.current, {})
        for field in engine.fields:
            options[field] = self.entries[field].get().strip()
        if engine.needs_key or engine.key_optional:
            self.keys[self.current] = self.key_entry.get().strip()
        if not engine.free:
            try:
                self.config["limits"][self.current] = max(0, int(self.limit_entry.get().strip() or 0))
            except ValueError:
                self.config["limits"][self.current] = 0
        if self.current == "openai":
            choice = self.context.get()
            options["context"] = 0 if choice == context_choices()[0] else int(choice)
            options["short"] = self.short.get()

    # ---------- проверка ----------

    def check(self):
        self.store_fields()
        name = self.current
        options = dict(self.config["options"].get(name, {}))
        key = self.keys.get(name, "") if name in self.keys else keystore.get(name)
        self.check_result.config(text=t("translator.checking_ai" if name == "openai" else "translator.checking"),
                                 fg=theme.MUTED)

        def job():
            ok, text = translators.check(name, options, key)
            # Окно обновляем из главного потока.
            self.top.after(0, lambda: self.check_result.config(text=text, fg=theme.OK if ok else theme.ERROR))
        threading.Thread(target=job, daemon=True).start()

    # ---------- сохранить ----------

    def save(self):
        self.store_fields()
        self.config["skip_languages"] = [code for code, variable in self.skip.items() if variable.get()]
        translators.set_config(self.config)
        for name, key in self.keys.items():
            if key != keystore.get(name):
                keystore.put(name, key)
        self.on_saved()
        self.top.destroy()


# Подсказки адресов ИИ (для README и проверок).
PRESETS = translator_openai.PRESETS
