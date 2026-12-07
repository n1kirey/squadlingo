# Небольшие окна-вопросы в стиле программы (с нашей полосой заголовка).

import tkinter as tk

import theme
import titlebar
from ui import t


def ask_choice(title, text, choices, parent):
    """Окно с текстом и кнопками. choices: [(ключ, надпись), ...], последняя — «отмена».
    Возвращает ключ нажатой кнопки или None (Esc, крестик)."""
    top = tk.Toplevel(parent)
    top.title(title)
    top.resizable(False, False)
    if parent.winfo_viewable():
        top.transient(parent)
    content = titlebar.decorate(top, minimize=False, maximize=False).body
    result = {"key": None}

    tk.Label(content, text=text, anchor="w", justify="left", wraplength=520).pack(
        fill="x", padx=14, pady=(14, 10))
    buttons = tk.Frame(content)
    buttons.pack(fill="x", padx=14, pady=(0, 14))

    def pick(key):
        result["key"] = key
        top.destroy()

    for key, label in reversed(choices):
        tk.Button(buttons, text=label, command=lambda k=key: pick(k)).pack(side="right", padx=(6, 0))
    top.bind("<Escape>", lambda event: top.destroy())

    top.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - top.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - top.winfo_reqheight()) // 3
    top.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    top.focus_force()
    top.grab_set()
    parent.wait_window(top)
    return result["key"]


def show_text(title, text, parent):
    """Сообщение с одной кнопкой «Понятно»."""
    ask_choice(title, text, [("ok", t("common.got_it"))], parent)


class Busy:
    """Долгая работа в фоне, пока окно программы отвечает.
    job() выполняется в отдельном потоке, done(результат, ошибка) — в окне."""

    def __init__(self, root, job, done):
        import threading
        self.root = root
        self.done = done
        self.result = None
        self.error = None
        self.finished = False
        threading.Thread(target=self.run, args=(job,), daemon=True).start()
        self.root.after(100, self.check)

    def run(self, job):
        try:
            self.result = job()
        except Exception as error:      # передаём в окно, там покажем
            self.error = error
        self.finished = True

    def check(self):
        if not self.finished:
            self.root.after(100, self.check)
            return
        self.done(self.result, self.error)


def muted_label(parent, text):
    return tk.Label(parent, text=text, fg=theme.MUTED, justify="left", anchor="w")
