# Выделение области чата мышью.
# Программа делает снимок экрана и показывает его на весь экран.
# Обведите чат рамкой (зажать левую кнопку и тянуть), затем Enter. Esc — отмена.
# Совет: откройте игру с видимым чатом, переключитесь сюда (Alt+Tab)
# и нажмите «Выделить мышью» — снимок будет сделан через 3 секунды.

import tkinter as tk

from PIL import Image, ImageTk

import theme
from ui import t


def grab_screen(monitor=1):
    import mss
    with mss.mss() as screen:
        monitors = screen.monitors
        area = monitors[monitor] if monitor < len(monitors) else monitors[1]
        shot = screen.grab(area)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX"), area


class RegionPicker:
    def __init__(self, root, on_done, monitor=1, delay_seconds=3, on_cancel=None):
        """on_done((лево, верх, право, низ) в долях экрана) после Enter.
        on_cancel() — если выбор отменён (Esc, слишком маленькая рамка, снимок не удался):
        тот, кто открыл выбор, должен вернуть своё окно."""
        self.root = root
        self.on_done = on_done
        self.on_cancel = on_cancel
        self.monitor = monitor
        self.note = tk.Toplevel(root)
        self.note.attributes("-topmost", True)
        self.note.overrideredirect(True)
        self.label = tk.Label(self.note, font=theme.font(14, bold=True), padx=20, pady=14,
                              bg=theme.SURFACE, fg=theme.TEXT)
        self.label.pack()
        self.note.geometry("+40+40")
        self.countdown(delay_seconds)

    def countdown(self, seconds):
        if seconds > 0:
            self.label.config(text=t("picker.countdown", n=seconds))
            self.note.after(1000, lambda: self.countdown(seconds - 1))
        else:
            self.note.destroy()
            self.root.after(150, self.show)

    def cancel(self):
        if getattr(self, "top", None) is not None and self.top.winfo_exists():
            self.top.destroy()
        if self.on_cancel:
            self.on_cancel()

    def show(self):
        try:
            self.image, area = grab_screen(self.monitor)
        except Exception as error:
            print("Снимок экрана не удался:", error)
            self.cancel()
            return
        self.top = tk.Toplevel(self.root)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        self.top.geometry(f"{area['width']}x{area['height']}+{area['left']}+{area['top']}")
        self.canvas = tk.Canvas(self.top, highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        self.photo = ImageTk.PhotoImage(self.image)
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.canvas.create_rectangle(20, 20, 820, 76, fill=theme.SURFACE, outline=theme.ACCENT)
        self.canvas.create_text(36, 48, anchor="w", fill=theme.TEXT, font=theme.font(13, bold=True),
                                text=t("picker.hint"))
        self.rect = None
        self.start = None
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.top.bind("<Return>", lambda event: self.finish())
        self.top.bind("<Escape>", lambda event: self.cancel())
        self.top.focus_force()

    def press(self, event):
        self.start = (event.x, event.y)
        if self.rect:
            self.canvas.delete(self.rect)
        self.rect = self.canvas.create_rectangle(event.x, event.y, event.x, event.y,
                                                 outline=theme.ACCENT, width=3)

    def drag(self, event):
        if self.rect:
            self.canvas.coords(self.rect, self.start[0], self.start[1], event.x, event.y)

    def finish(self):
        if not self.rect:
            self.cancel()
            return
        x1, y1, x2, y2 = self.canvas.coords(self.rect)
        width, height = self.image.size
        box = [round(min(x1, x2) / width, 4), round(min(y1, y2) / height, 4),
               round(max(x1, x2) / width, 4), round(max(y1, y2) / height, 4)]
        self.top.destroy()
        if box[2] - box[0] > 0.01 and box[3] - box[1] > 0.01:
            self.on_done(box)
        else:
            self.cancel()                  # рамка слишком маленькая: как отмена
