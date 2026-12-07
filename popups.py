# Маленькие окна поверх всего, которые открываются по горячей клавише:
#   ReplyPopup   — быстрый ответ: пишешь по-русски, получаешь перевод в буфере;
#   CatalogPopup — каталог своих фраз: 1, 2, 3 выбирают, Esc закрывает.
#
# Окна только принимают нажатия, пока они сами активны. В игру ничего
# не отправляется: текст попадает в буфер обмена, вставляет его игрок (Ctrl+V).

import tkinter as tk
from tkinter import ttk

import languages
import theme
import titlebar
import translators
from ui import t


def choice_from_code(code):
    """'pl' -> 'PL  польский'. Язык не из списка: 'it' -> 'IT  it'."""
    return languages.label(code) + "  " + languages.name(code)


def language_choices(extra=()):
    """Строки для выпадающего списка языков: 'EN  английский'. extra — коды языков
    не из списка (итальянский, чешский…), которые встретились в бою."""
    codes = list(languages.LANGUAGES) + [c for c in extra if c and c not in languages.LANGUAGES]
    return [choice_from_code(code) for code in codes]


def code_from_choice(choice):
    """'EN  английский' -> 'en', 'IT  it' -> 'it'."""
    for code in languages.LANGUAGES:
        if choice == choice_from_code(code):
            return code
    parts = choice.split()
    return parts[-1] if parts else "en"


class BasePopup:
    """Общее: окно поверх всех, по центру сверху экрана, закрывается по Esc."""

    def __init__(self, root, title, on_close):
        self.on_close = on_close
        self.closed = False
        self.top = tk.Toplevel(root)
        self.top.title(title)
        self.top.attributes("-topmost", True)
        self.top.resizable(False, False)
        # Своя полоса заголовка; содержимое окна кладём в self.content.
        self.titlebar = titlebar.decorate(self.top, minimize=False, maximize=False)
        self.content = self.titlebar.body
        self.top.configure(highlightthickness=1, highlightbackground=theme.BORDER)
        self.top.bind("<Escape>", lambda event: self.close())
        self.top.protocol("WM_DELETE_WINDOW", self.close)
        self.font = theme.font(12)
        self.font_small = theme.font(9)

    def place(self):
        self.top.update_idletasks()
        width = self.top.winfo_reqwidth()
        x = (self.top.winfo_screenwidth() - width) // 2
        self.top.geometry(f"+{x}+120")

    def close(self):
        if not self.closed:
            self.closed = True
            self.top.destroy()
            self.on_close()


class ReplyPopup(BasePopup):
    """Быстрый ответ.

    recipients: [{"nick": "Ivan_PL", "lang": "pl"}, ...], первым идёт адресат
                по умолчанию (последний написавший).
    on_send(текст, язык, ник) вызывается по Enter.
    """

    def __init__(self, root, recipients, on_send, on_close):
        super().__init__(root, t("reply.title"), on_close)
        self.recipients = recipients
        self.on_send = on_send

        row = tk.Frame(self.content)
        row.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(row, text=t("reply.to"), font=self.font).pack(side="left")
        self.nick_box = ttk.Combobox(row, state="readonly", width=22, font=self.font,
                                     values=[r["nick"] for r in recipients])
        self.nick_box.pack(side="left", padx=6)
        self.lang_box = ttk.Combobox(row, state="readonly", width=18, font=self.font,
                                     values=language_choices(r["lang"] for r in recipients))
        self.lang_box.pack(side="left")
        self.nick_box.bind("<<ComboboxSelected>>", lambda event: self.nick_changed())

        self.entry = tk.Entry(self.content, width=60, font=self.font)
        self.entry.pack(fill="x", padx=10, pady=4)
        self.entry.bind("<Return>", lambda event: self.send())
        self.entry.bind("<Up>", lambda event: self.next_recipient(-1))
        self.entry.bind("<Down>", lambda event: self.next_recipient(1))

        self.status = tk.Label(self.content, font=self.font_small, fg=theme.MUTED,
                               text=t("reply.hint"))
        self.status.pack(anchor="w", padx=10, pady=(0, 10))

        self.nick_box.current(0)
        self.nick_changed()
        self.place()
        self.entry.focus_force()

    def nick_changed(self):
        recipient = self.recipients[self.nick_box.current()]
        self.lang_box.set(choice_from_code(recipient["lang"]))

    def next_recipient(self, step):
        index = (self.nick_box.current() + step) % len(self.recipients)
        self.nick_box.current(index)
        self.nick_changed()
        return "break"

    def send(self):
        text = self.entry.get().strip()
        if not text:
            return
        self.status.config(text=t("reply.translating"))
        self.entry.config(state="disabled")
        nick = self.recipients[self.nick_box.current()]["nick"]
        self.on_send(text, code_from_choice(self.lang_box.get()), nick)

    def show_error(self, text):
        self.status.config(text=t("reply.error", error=text), fg=theme.ERROR)
        self.entry.config(state="normal")


class CatalogPopup(BasePopup):
    """Каталог своих фраз.

    items: список фраз и папок из phrases.py
    on_pick(текст, язык, ник) вызывается при выборе фразы.
    """

    def __init__(self, root, items, recipients, my_language, on_pick, on_close):
        super().__init__(root, t("catalog.title"), on_close)
        self.root_items = items
        self.path = []                # открытые папки
        self.recipients = recipients
        self.recipient_index = 0
        self.my_language = my_language
        self.on_pick = on_pick

        self.header = tk.Label(self.content, font=self.font, anchor="w")
        self.header.pack(fill="x", padx=10, pady=(10, 4))
        self.body = tk.Frame(self.content)
        self.body.pack(fill="x", padx=10)
        self.status = tk.Label(self.content, font=self.font_small, fg=theme.MUTED, anchor="w",
                               text=t("catalog.hint"))
        self.status.pack(fill="x", padx=10, pady=(6, 10))

        self.top.bind("<Key>", self.key_pressed)
        self.top.bind("<Tab>", lambda event: self.next_recipient())
        self.top.bind("<BackSpace>", lambda event: self.go_up())
        self.draw()
        self.place()
        self.top.focus_force()

    def current_items(self):
        items = self.root_items
        for index in self.path:
            items = items[index]["items"]
        return items

    def recipient(self):
        return self.recipients[self.recipient_index]

    def draw(self):
        recipient = self.recipient()
        folder = " / ".join(self.folder_names())
        self.header.config(text=t("catalog.to", nick=recipient["nick"], lang=languages.label(recipient["lang"]))
                                + ("     " + t("catalog.folder", folder=folder) if folder else ""))
        for widget in self.body.winfo_children():
            widget.destroy()

        items = self.current_items()
        if not items:
            tk.Label(self.body, font=self.font, fg=theme.MUTED,
                     text=t("catalog.empty")).pack(anchor="w")
        for number, item in enumerate(items[:10]):
            key = str((number + 1) % 10)  # 1..9, затем 0
            if "folder" in item:
                text = f"{key}.  📁 {item['folder']}"
            else:
                text = f"{key}.  {item['text']}"
                ready = translators.cached(item["text"], self.my_language, recipient["lang"])
                if ready and recipient["lang"] != self.my_language:
                    text += "   →  " + ready
            label = tk.Label(self.body, text=text, font=self.font, anchor="w", cursor="hand2")
            label.pack(fill="x", anchor="w")
            label.bind("<Button-1>", lambda event, n=number: self.choose(n))

    def folder_names(self):
        names, items = [], self.root_items
        for index in self.path:
            names.append(items[index]["folder"])
            items = items[index]["items"]
        return names

    def key_pressed(self, event):
        if event.char.isdigit():
            number = (int(event.char) - 1) % 10   # '1' -> 0, ..., '0' -> 9
            self.choose(number)

    def choose(self, number):
        items = self.current_items()
        if number >= len(items):
            return
        item = items[number]
        if "folder" in item:
            self.path.append(number)
            self.draw()
        else:
            self.status.config(text=t("reply.translating"))
            recipient = self.recipient()
            self.on_pick(item["text"], recipient["lang"], recipient["nick"])

    def go_up(self):
        if self.path:
            self.path.pop()
            self.draw()

    def next_recipient(self):
        self.recipient_index = (self.recipient_index + 1) % len(self.recipients)
        self.draw()
        return "break"

    def show_error(self, text):
        self.status.config(text=t("reply.error", error=text), fg=theme.ERROR)
