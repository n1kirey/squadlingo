# Оверлей: полупрозрачное окно поверх всех окон с последними сообщениями.
#
# Важно:
#   - это обычное окно Windows «поверх всех», в игру ничего не внедряется;
#   - клики мыши проходят сквозь окно (стиль WS_EX_TRANSPARENT),
#     поэтому оно не мешает целиться и не забирает фокус у игры;
#   - видно только в режиме игры «Окно без рамки», в полноэкранном режиме
#     игра рисуется поверх всех окон;
#   - по умолчанию выключен: про вывод поверх игры на форуме Gaijin спорят.

import ctypes
import time
import tkinter as tk

import languages
import theme
from ui import t

user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x80000
WS_EX_TRANSPARENT = 0x20
WS_EX_TOOLWINDOW = 0x80
WS_EX_NOACTIVATE = 0x8000000

BACKGROUND = theme.BG


class Overlay:
    def __init__(self, root, settings, on_moved):
        """settings: словарь из профиля (x, y, width, height, count, seconds,
        opacity, font_size). on_moved(x, y, ширина, высота) — после настройки."""
        self.settings = settings
        self.on_moved = on_moved
        self.items = []          # [(время прихода, сообщение)]
        self.setup_mode = False

        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)          # без рамки и заголовка
        self.top.attributes("-topmost", True)
        self.top.attributes("-alpha", settings.get("opacity", 0.8))
        self.top.configure(bg=BACKGROUND)
        self.top.geometry("{}x{}+{}+{}".format(settings.get("width", 520), settings.get("height", 220),
                                               settings.get("x", 40), settings.get("y", 300)))

        size = settings.get("font_size", 14)
        self.font = theme.font(size, bold=True)
        self.font_small = theme.font(max(size - 4, 8))
        self.box = tk.Frame(self.top, bg=BACKGROUND)
        self.box.pack(fill="both", expand=True, padx=8, pady=6)

        # Элементы режима настройки (видны только в нём).
        self.setup_bar = tk.Frame(self.top, bg=theme.ACCENT)
        # Подсказка переносится по ширине оверлея (на других языках она длиннее).
        tk.Label(self.setup_bar, text=t("overlay.setup_hint"), justify="left",
                 wraplength=max(settings.get("width", 520) - 150, 150),
                 bg=theme.ACCENT, fg=theme.BG).pack(side="left", padx=6)
        tk.Button(self.setup_bar, text=t("overlay.done"), command=self.finish_setup).pack(side="right", padx=4, pady=2)
        self.grip = tk.Label(self.top, text="◢", bg=BACKGROUND, fg=theme.ACCENT, cursor="size_nw_se")

        self.top.update_idletasks()
        self.set_click_through(True)
        self.top.withdraw()           # пока сообщений нет, окно не видно
        self.tick()

    # ---------- сообщения ----------

    def add(self, message):
        self.items.append((time.time(), message))
        self.items = self.items[-self.settings.get("count", 5):]
        self.redraw()

    def replace(self, message):
        self.items = [(t, message if m["uid"] == message["uid"] else m) for t, m in self.items]
        self.redraw()

    def tick(self):
        """Раз в секунду убирает сообщения старше N секунд."""
        if not self.top.winfo_exists():
            return
        limit = time.time() - self.settings.get("seconds", 10)
        fresh = [(t, m) for t, m in self.items if t >= limit]
        if len(fresh) != len(self.items):
            self.items = fresh
            self.redraw()
        self.top.after(1000, self.tick)

    def redraw(self):
        for widget in self.box.winfo_children():
            widget.destroy()
        width = self.top.winfo_width() - 30
        if self.setup_mode and not self.items:
            # Пример переносится по ширине оверлея (на других языках он длиннее).
            tk.Label(self.box, text=t("overlay.sample"), font=self.font, justify="left",
                     wraplength=max(width, 150), bg=BACKGROUND, fg=theme.TEXT, anchor="w").pack(fill="x")
        for _, m in self.items:
            color = theme.OWN if m.get("own") else (theme.ENEMY if m.get("enemy") else theme.ACCENT)
            line = tk.Frame(self.box, bg=BACKGROUND)
            line.pack(fill="x", anchor="w")
            tk.Label(line, text=f"[{languages.label(m['lang'])}] {m['nick']}:", font=self.font,
                     bg=BACKGROUND, fg=color).pack(side="left", anchor="n")
            tk.Label(line, text=m["translation"] or m["text"], font=self.font, bg=BACKGROUND,
                     fg=theme.TEXT, anchor="w", justify="left",
                     wraplength=max(width - 150, 100)).pack(side="left", fill="x")
        if self.items or self.setup_mode:
            self.top.deiconify()
            self.top.attributes("-topmost", True)
        else:
            self.top.withdraw()

    # ---------- клики сквозь окно ----------

    def hwnd(self):
        return int(self.top.wm_frame(), 16)

    def set_click_through(self, on):
        style = user32.GetWindowLongW(self.hwnd(), GWL_EXSTYLE)
        style |= WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        if on:
            style |= WS_EX_TRANSPARENT
        else:
            style &= ~WS_EX_TRANSPARENT
        user32.SetWindowLongW(self.hwnd(), GWL_EXSTYLE, style)

    # ---------- режим настройки: перетаскивание и размер ----------

    def start_setup(self):
        self.setup_mode = True
        self.set_click_through(False)
        self.setup_bar.pack(side="top", fill="x", before=self.box)
        self.grip.place(relx=1.0, rely=1.0, anchor="se")
        # Привязка к окну действует на все элементы внутри него.
        self.top.bind("<ButtonPress-1>", self.drag_start)
        self.top.bind("<B1-Motion>", self.drag_move)
        # Уголок меняет размер; "break" не даёт заодно двигать окно.
        self.grip.bind("<ButtonPress-1>", lambda e: (self.drag_start(e), "break")[1])
        self.grip.bind("<B1-Motion>", lambda e: (self.resize_move(e), "break")[1])
        self.redraw()

    def finish_setup(self):
        self.setup_mode = False
        self.setup_bar.pack_forget()
        self.grip.place_forget()
        for widget in (self.top, self.grip):
            widget.unbind("<ButtonPress-1>")
            widget.unbind("<B1-Motion>")
        self.set_click_through(True)
        self.top.update_idletasks()
        self.on_moved(self.top.winfo_x(), self.top.winfo_y(),
                      self.top.winfo_width(), self.top.winfo_height())
        self.redraw()

    def drag_start(self, event):
        self.start = (event.x_root, event.y_root, self.top.winfo_x(), self.top.winfo_y(),
                      self.top.winfo_width(), self.top.winfo_height())

    def drag_move(self, event):
        x0, y0, left, top, width, height = self.start
        self.top.geometry(f"+{left + event.x_root - x0}+{top + event.y_root - y0}")

    def resize_move(self, event):
        x0, y0, left, top, width, height = self.start
        new_width = max(250, width + event.x_root - x0)
        new_height = max(100, height + event.y_root - y0)
        self.top.geometry(f"{new_width}x{new_height}")

    def destroy(self):
        self.top.destroy()
