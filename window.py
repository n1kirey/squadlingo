# Модуль «Вывод»: отдельное окно программы с последними сообщениями.
#
# Вид сообщения:
#   [PL] Ivan: перевод
#        оригинал · команде            <- мелким серым шрифтом
#
# Клик по сообщению открывает меню выбора языка для этого игрока.

import tkinter as tk
from tkinter import ttk

import languages
import theme
import titlebar
from ui import t


class ChatWindow:
    def __init__(self, profile, on_language_chosen, buttons, menus):
        """on_language_chosen(nick, lang) вызывается, когда игрок выбрал язык
        в меню. lang=None означает «вернуть АВТО».
        buttons: [(надпись, функция), ...] для кнопок в верхней строке.
        menus: [(надпись, функция_пунктов), ...] для выпадающих меню.
            функция_пунктов() возвращает [(надпись, функция) или None для черты]."""
        self.max_messages = profile.get("max_messages", 30)
        self.on_language_chosen = on_language_chosen
        self.messages = []  # сообщения в порядке прихода
        self.on_add_slang = None  # on_add_slang(сообщение): пункт правого щелчка
        self.on_blacklist = None  # on_blacklist(сообщение): «В чёрный список…»
        self.on_hidden_click = None  # щелчок по строке «скрыто сообщений: N»
        self.hidden_count = 0

        self.root = tk.Tk()
        theme.apply(self.root)          # тёмная тема для всех окон программы
        self.root.title(t("window.title", game=profile.get("name", "")))
        self.root.geometry(theme.size(self.root, 840, 560))
        # Своя полоса заголовка (значок, название, точка связи, кнопки окна).
        # Всё остальное окно лежит в self.body под ней.
        self.titlebar = titlebar.decorate(self.root, status_dot=True)
        self.body = self.titlebar.body

        size = profile.get("font_size", 12)
        self.size = size
        self.compact = False
        self.font_main = theme.font(size)
        self.font_nick = theme.font(size, bold=True)
        self.font_small = theme.font(max(size - 3, 8))
        self.font_lang = theme.font(max(size - 3, 8), bold=True)

        # Верх окна: строка кнопок и меню, под ней строка состояния связи с игрой.
        # (Раньше состояние стояло слева от кнопок, но с четырьмя меню ему не хватало места.)
        self.top = tk.Frame(self.body)
        self.top.pack(fill="x", padx=10, pady=8)
        bar = tk.Frame(self.top)
        bar.pack(fill="x")
        for text, items in reversed(menus):
            button = tk.Menubutton(bar, text=text + " ▾")
            menu = tk.Menu(button, tearoff=0)
            menu.config(postcommand=lambda m=menu, f=items: self.fill_menu(m, f()))
            button.config(menu=menu)
            button.pack(side="right", padx=(0, 6))
        self.buttons = []
        for text, command in reversed(buttons):
            button = tk.Button(bar, text=text, command=command)
            button.pack(side="right", padx=(0, 6))
            self.buttons.insert(0, button)   # в том же порядке, что и в списке buttons
        self.status = tk.Label(self.top, text=t("window.starting"), anchor="w", justify="left", fg=theme.MUTED)
        self.status.pack(fill="x", pady=(6, 0))
        # «Скрыто сообщений: N» — чёрный список с действием «скрывать». Щелчок открывает список.
        self.hidden_label = tk.Label(self.top, anchor="w", fg=theme.WARN, cursor="hand2",
                                     font=theme.font(max(size - 2, 8)))
        self.hidden_label.bind("<Button-1>", lambda event: self.on_hidden_click and self.on_hidden_click())
        # Длинное состояние переносится по ширине окна.
        self.top.bind("<Configure>", lambda event: self.status.config(
            wraplength=max(self.top.winfo_width() - 8, 80)))
        # Тонкая линия под верхней строкой.
        self.top_line = tk.Frame(self.body, height=1, bg=theme.BORDER)
        self.top_line.pack(fill="x")

        # Строка с подсказкой (например, адрес страницы для телефона).
        self.info = tk.Label(self.body, anchor="w", justify="left", fg=theme.ACCENT,
                             font=theme.font(size, bold=True), pady=6)
        # Длинная подсказка переносится по ширине окна.
        self.root.bind("<Configure>", lambda event: self.info.config(
            wraplength=max(self.root.winfo_width() - 20, 200)), add="+")

        # Оранжевая полоса: оверлей включили с телефона. Видна и в компактном режиме.
        self.banner = tk.Frame(self.body, bg=theme.BANNER)
        tk.Label(self.banner, text=t("window.overlay_from_phone"), bg=theme.BANNER,
                 fg=theme.BANNER_TEXT, font=theme.font(size + 1, bold=True)
                 ).pack(side="left", padx=10, pady=6)
        self.banner_button = tk.Button(self.banner, text=t("window.switch_off"), bg=theme.BG,
                                       activebackground=theme.SURFACE)
        self.banner_button.pack(side="right", padx=10, pady=6)

        # QR-код для телефона (рисуется квадратиками на холсте).
        # Фон белый нарочно: тёмный QR-код телефоны читают плохо.
        self.qr = tk.Canvas(self.body, bg="white", highlightthickness=0)
        self.qr_size = 0

        # Подсказка в компактном режиме.
        self.compact_hint = tk.Label(self.body, anchor="w", fg=theme.MUTED, font=self.font_small)
        self.root.bind("<Escape>", lambda event: self.set_compact(False))
        self.compact_key = None
        self.on_compact_key = None   # что делать по клавише компактного режима (задаёт main.py)

        # Нижняя панель: последний скопированный ответ КРУПНО.
        # Нужна, если игра не принимает Ctrl+V: тогда текст можно набрать вручную.
        self.copied = tk.Frame(self.body, bg=theme.SURFACE)
        self.copied_title = tk.Label(self.copied, bg=theme.SURFACE, fg=theme.MUTED,
                                     font=self.font_small, anchor="w")
        self.copied_title.pack(fill="x", padx=12, pady=(8, 0))
        self.copied_text = tk.Label(self.copied, bg=theme.SURFACE, fg=theme.TEXT, anchor="w",
                                    justify="left", font=theme.font(size + 6, bold=True))
        self.copied_text.pack(fill="x", padx=12, pady=(2, 10))
        # Перенос строк по ширине окна, а не по жёстким 640 точкам.
        self.copied.bind("<Configure>", lambda event: self.fit_copied(event.width))
        # Обратный перевод ответа мелкой строкой (если включён в «Настройках»).
        self.back_text = tk.Label(self.copied, bg=theme.SURFACE, fg=theme.MUTED, anchor="w",
                                  justify="left", font=self.font_small)

        # Поле с сообщениями (только для чтения).
        frame = tk.Frame(self.body)
        frame.pack(fill="both", expand=True, padx=0, pady=0)
        scrollbar = ttk.Scrollbar(frame, orient="vertical")
        scrollbar.pack(side="right", fill="y")
        self.text = tk.Text(frame, wrap="word", font=self.font_main,
                            yscrollcommand=scrollbar.set, cursor="arrow",
                            padx=14, pady=8, spacing1=2)
        self.text.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=self.text.yview)

        self.text.tag_configure("ally", foreground=theme.ACCENT, font=self.font_nick)
        self.text.tag_configure("enemy", foreground=theme.ENEMY, font=self.font_nick)
        self.text.tag_configure("own", foreground=theme.OWN, font=self.font_nick)
        self.text.tag_configure("lang", foreground=theme.MUTED, font=self.font_lang)
        self.text.tag_configure("small", foreground=theme.MUTED, font=self.font_small,
                                lmargin1=24, lmargin2=24, spacing3=8)
        self.text.tag_configure("note", foreground=theme.WARN, font=self.font_small)
        # Тихая подсветка сообщения, в котором обращаются к вам.
        self.text.tag_configure("mention", background=theme.MENTION)
        # Тонкие линии между сообщениями (по одной на сообщение, кроме первого).
        self.separators = []
        self.text.bind("<Configure>", lambda event: self.fit_separators())
        self.text.config(state="disabled")

        self.hint = t("window.click_hint")

    # ---------- работа с сообщениями ----------

    def add_message(self, message):
        self.messages.append(message)
        self.messages = self.messages[-self.max_messages:]
        self.redraw()

    def replace_message(self, message):
        """Сообщение переведено заново (после ручного выбора языка)."""
        for index, old in enumerate(self.messages):
            if old["uid"] == message["uid"]:
                self.messages[index] = message
        self.redraw()

    def clear(self):
        self.messages = []
        self.redraw()

    def show_copied(self, nick, lang, original, translated):
        """Показывает внизу окна крупно то, что сейчас лежит в буфере обмена."""
        self.copied_title.config(text=t("window.copied", nick=nick, lang=languages.label(lang),
                                        text=original))
        self.copied_text.config(text=translated)
        self.show_back(None)
        if not self.copied.winfo_ismapped() and not self.compact:
            self.copied.pack(side="bottom", fill="x", before=self.text.master)

    def fit_copied(self, width):
        wrap = max(width - 24, 200)
        self.copied_text.config(wraplength=wrap)
        self.back_text.config(wraplength=wrap)

    def show_back(self, text):
        """Мелкая строка «Обратно: …» под ответом. text=None прячет её."""
        if text:
            self.back_text.config(text=t("window.back_translation", text=text))
            self.back_text.pack(fill="x", padx=12, pady=(0, 10))
        else:
            self.back_text.pack_forget()
            self.back_text.config(text="")

    def add_hidden(self, count=1):
        """Ещё count сообщений скрыто чёрным списком: обновляем строку-счётчик."""
        self.hidden_count += count
        if self.hidden_count:
            self.hidden_label.config(text=t("window.hidden", n=self.hidden_count))
            if not self.hidden_label.winfo_ismapped():
                self.hidden_label.pack(fill="x", pady=(2, 0))
        else:
            self.hidden_label.pack_forget()

    def reset_hidden(self):
        self.hidden_count = 0
        self.add_hidden(0)

    def fill_menu(self, menu, items):
        """Перестраивает выпадающее меню перед каждым открытием."""
        menu.delete(0, "end")
        for item in items:
            if item is None:
                menu.add_separator()
            else:
                label, command = item
                if isinstance(command, list):
                    # Подменю (например, «Язык интерфейса»): те же цвета, что у меню.
                    sub = tk.Menu(menu, tearoff=0, **{option: menu.cget(option) for option in
                                                      ("bg", "fg", "activebackground", "activeforeground")})
                    self.fill_menu(sub, command)
                    menu.add_cascade(label=label, menu=sub)
                    continue
                menu.add_command(label=label, command=command,
                                 state="normal" if command else "disabled")

    def show_info(self, text):
        """Строка подсказки под кнопками. text=None прячет её."""
        if text:
            self.info.config(text=text)
            if not self.info.winfo_ismapped() and not self.compact:
                self.info.pack(fill="x", padx=12, after=self.top_line)
        else:
            self.info.pack_forget()
            self.info.config(text="")

    def show_banner(self, on, on_switch_off=None):
        """Показывает или прячет полосу «Оверлей включён с телефона»."""
        if on:
            self.banner_button.config(command=on_switch_off)
            if not self.banner.winfo_ismapped():
                self.banner.pack(fill="x", before=self.text.master)
        else:
            self.banner.pack_forget()

    def show_qr(self, matrix):
        """Рисует QR-код под строкой подсказки. matrix=None прячет его."""
        self.qr.delete("all")
        if not matrix:
            self.qr.pack_forget()
            return
        cell, border = 5, 4                    # размер квадратика и белая рамка
        self.qr_size = (len(matrix) + border * 2) * cell
        self.qr.config(width=self.qr_size, height=self.qr_size)
        for y, row in enumerate(matrix):
            for x, dark in enumerate(row):
                if dark:
                    left, top = (x + border) * cell, (y + border) * cell
                    self.qr.create_rectangle(left, top, left + cell, top + cell,
                                             fill="black", outline="")
        if not self.compact:
            self.qr.pack(anchor="w", padx=12, pady=6, after=self.info)

    # ---------- второй монитор и компактный режим ----------

    def move_to_monitor(self, rect):
        """Переносит окно на монитор (x, y, ширина, высота) и разворачивает."""
        x, y, width, height = rect
        self.root.state("normal")
        self.root.geometry(f"{min(width, 800)}x{min(height, 600)}+{x + 40}+{y + 40}")
        self.root.update()
        self.root.state("zoomed")

    def set_compact(self, on):
        """Компактный режим: только сообщения, шрифт крупнее, без кнопок."""
        if on == self.compact:
            return
        self.compact = on
        extra = 4 if on else 0
        self.font_main.configure(size=self.size + extra)
        self.font_nick.configure(size=self.size + extra)
        self.font_small.configure(size=max(self.size - 3, 8) + extra)
        self.font_lang.configure(size=max(self.size - 3, 8) + extra)
        if on:
            self.top.pack_forget()
            self.top_line.pack_forget()
            self.info.pack_forget()
            self.qr.pack_forget()
            self.copied.pack_forget()
            self.compact_hint.pack(side="bottom", fill="x", padx=8, before=self.text.master)
        else:
            self.compact_hint.pack_forget()
            # Кнопки возвращаются на самый верх, выше оранжевой полосы.
            first = self.banner if self.banner.winfo_ismapped() else self.text.master
            self.top.pack(fill="x", padx=10, pady=8, before=first)
            self.top_line.pack(fill="x", after=self.top)
            if self.info.cget("text"):
                self.info.pack(fill="x", padx=12, after=self.top_line)
            if self.qr.find_all():
                self.qr.pack(anchor="w", padx=12, pady=6, after=self.info)
            if self.copied_text.cget("text"):
                self.copied.pack(side="bottom", fill="x", before=self.text.master)

    def set_compact_key(self, key, command):
        """Клавиша компактного режима (работает, когда активно окно программы)."""
        import hotkeys
        if self.compact_key:
            self.root.unbind(hotkeys.tk_sequence(self.compact_key))
        self.compact_key = key
        self.root.bind(hotkeys.tk_sequence(key), lambda event: command())
        self.compact_hint.config(text=t("window.compact_hint", key=key))

    def set_status(self, text):
        self.status.config(text=text)

    def at_bottom(self):
        """Игрок смотрит в самый низ чата (не прокрутил вверх)."""
        return self.text.yview()[1] >= 0.999

    def redraw(self):
        # Автопрокрутка только если игрок у низа: если он листает выше, не мотаем вниз.
        follow = self.at_bottom()
        position = self.text.yview()[0]
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        for line in self.separators:
            line.destroy()
        self.separators = []

        if not self.messages:
            self.text.insert("end", t("window.no_messages") + "\n" + self.hint, "small")

        for number, message in enumerate(self.messages):
            if number > 0:
                # Тонкая линия между сообщениями: полоска высотой 1 пиксель.
                line = tk.Frame(self.text, height=1, bg=theme.BORDER)
                self.separators.append(line)
                self.text.window_create("end", window=line, pady=6)
                self.text.insert("end", "\n")
            tag = "m" + str(message["uid"])
            start = self.text.index("end-1c")

            # Строка 1: [PL] Ник: перевод
            self.text.insert("end", "[" + languages.label(message["lang"]) + "] ", "lang")
            if message.get("own"):
                nick_tag = "own"
            elif message.get("enemy"):
                nick_tag = "enemy"
            else:
                nick_tag = "ally"
            self.text.insert("end", message["nick"], nick_tag)
            self.text.insert("end", ": ")
            shown = message["translation"] or message["text"]
            self.text.insert("end", shown)
            if message["note"]:
                self.text.insert("end", "  (" + message["note"] + ")", "note")
            self.text.insert("end", "\n")

            # Строка 2 мелким шрифтом: оригинал, канал, ручной выбор.
            details = []
            if message["translation"]:
                details.append(message["text"])
            if message.get("mode"):
                details.append(message["mode"])
            if message.get("manual"):
                details.append(t("window.manual_language"))
            for explanation in message.get("slang", []):
                details.append(explanation)
            if message.get("by"):
                details.append(message["by"])
            if details:
                self.text.insert("end", " · ".join(details) + "\n", "small")

            # Всё сообщение кликабельно: открывает меню языков.
            self.text.tag_add(tag, start, "end-1c")
            if message.get("mention"):
                self.text.tag_add("mention", start, "end-1c")
            self.text.tag_bind(tag, "<Button-1>",
                               lambda event, m=message: self.show_language_menu(event, m))
            # Правый щелчок: то же меню языков плюс «Добавить в словарь сленга…».
            self.text.tag_bind(tag, "<Button-3>",
                               lambda event, m=message: self.show_language_menu(event, m, extra=True))

        self.fit_separators()
        self.text.config(state="disabled")
        if follow:
            self.text.see("end")
        else:
            self.text.yview_moveto(position)

    def fit_separators(self):
        """Линии между сообщениями растягиваются на ширину поля."""
        width = max(self.text.winfo_width() - 40, 50)
        for line in self.separators:
            line.config(width=width)

    # ---------- ручной выбор языка ----------

    def show_language_menu(self, event, message, extra=False):
        nick = message["nick"]
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label=t("window.player_language", nick=nick), state="disabled")
        menu.add_separator()
        menu.add_command(label=t("window.auto_language"),
                         command=lambda: self.on_language_chosen(nick, None))
        for code, (label, _) in languages.LANGUAGES.items():
            menu.add_command(label=label + "  " + languages.name(code),
                             command=lambda c=code: self.on_language_chosen(nick, c))
        if extra and (self.on_add_slang or self.on_blacklist):
            menu.add_separator()
        if extra and self.on_add_slang:
            menu.add_command(label=t("window.add_slang"),
                             command=lambda: self.on_add_slang(message))
        if extra and self.on_blacklist:
            menu.add_command(label=t("window.to_blacklist"),
                             command=lambda: self.on_blacklist(message))
        menu.tk_popup(event.x_root, event.y_root)
        return "break"

    def run(self):
        self.redraw()
        self.root.mainloop()
