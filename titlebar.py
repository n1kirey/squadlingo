# Своя полоса заголовка «Тёмный минимализм» вместо системной.
#
# Как это сделано (только Windows):
#   окно остаётся обычным окном Windows с рамкой, но мы перехватываем
#   два сообщения, которые Windows шлёт окну:
#     WM_NCCALCSIZE — «сколько места занимает рамка»: отвечаем, что системной
#                     полосы заголовка нет, а боковые рамки остаются;
#     WM_NCHITTEST  — «что под мышью»: над нашей полосой отвечаем «заголовок»,
#                     у краёв — «край для изменения размера».
#   Поэтому перетаскивание, прижатие к краю экрана (Win+стрелки, к краю мышью),
#   двойной щелчок для развёртывания, меню Alt+Пробел и панель задач работают
#   средствами самой Windows, а не нашим кодом.
#
# Если что-то не так, «Настройки → Системный заголовок» возвращает обычную рамку
# (переменная CUSTOM ниже; хранится в %APPDATA%\<APP_NAME>\settings.json).

import ctypes
import os
import sys
import tkinter as tk
from ctypes import wintypes

import paths
import theme
from ui import t

CUSTOM = True                 # False — обычный системный заголовок

BAR_BG = "#0f1114"            # цвет полосы
BAR_HOVER = "#23272e"         # кнопка под мышью
CLOSE_HOVER = "#e04848"       # «закрыть» под мышью
DOT_ON = "#6fcf97"            # игра на связи
DOT_OFF = "#5c626c"           # связи нет
HEIGHT = 36                   # высота полосы при масштабе 100%
EDGE = 6                      # ширина края для изменения размера сверху

ICON = paths.bundled("app.ico")

# ---------- Windows ----------
user32 = ctypes.windll.user32
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, ctypes.c_uint,
                             wintypes.WPARAM, wintypes.LPARAM)
user32.CallWindowProcW.restype = ctypes.c_ssize_t
user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, ctypes.c_uint,
                                   wintypes.WPARAM, wintypes.LPARAM]
user32.SetWindowLongPtrW.restype = ctypes.c_void_p
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_uint]
user32.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, ctypes.c_uint]
user32.GetDpiForWindow.argtypes = [wintypes.HWND]

GWLP_WNDPROC = -4
WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
WM_NCDESTROY = 0x0082
HTCLIENT, HTCAPTION = 1, 2
HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT = 10, 11, 12, 13, 14
SWP_FRAMECHANGED = 0x0020
SWP_NOMOVE, SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x0002, 0x0001, 0x0004, 0x0010
SM_CYFRAME, SM_CXPADDEDBORDER = 33, 92


WM_NCLBUTTONDOWN = 0x00A1
user32.PostMessageW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]


def start_drag(hwnd):
    """Как будто нажали на системный заголовок: дальше окно ведёт Windows
    (перетаскивание, прижатие к краю, развёрнутое окно возвращается к обычному).
    Сообщение именно ставим в очередь (PostMessage), а не отправляем сразу:
    иначе Windows крутит перетаскивание внутри нашего вызова, и Tk
    обрабатывает свои события в неподходящий момент (программа падает)."""
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    user32.ReleaseCapture()
    user32.PostMessageW(hwnd, WM_NCLBUTTONDOWN, HTCAPTION,
                        (point.x & 0xFFFF) | ((point.y & 0xFFFF) << 16))


class NCCALCSIZE_PARAMS(ctypes.Structure):
    _fields_ = [("rgrc", wintypes.RECT * 3), ("lppos", ctypes.c_void_p)]


def prepare_process():
    """Один раз при запуске: свой значок на панели задач, а не значок Python."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(paths.APP_NAME + ".ChatTranslator")
    except Exception:
        pass


def set_icon(window):
    if os.path.exists(ICON):
        try:
            window.iconbitmap(default=ICON)   # и для всех окон, созданных после
        except tk.TclError:
            pass


def dark_frame(window, custom):
    """Тёмная тонкая рамка окна вместо цвета акцента Windows (только Windows 11),
    а у системного заголовка — тёмная тема. Если Windows не умеет, ничего не делаем."""
    try:
        hwnd = int(window.wm_frame(), 16)
        dwm = ctypes.windll.dwmapi
        value = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), 4)     # тёмный режим рамки
        if custom:
            color = ctypes.c_int(0x00372F2B)                            # #2b2f37 (в Windows BGR)
            dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(color), 4)  # цвет рамки
    except Exception:
        pass


class TitleBar:
    """Полоса заголовка окна. decorate() создаёт её и возвращает рамку
    для содержимого окна (body): элементы окна кладутся в body, а не в окно."""

    def __init__(self, window, status_dot=False, minimize=True, maximize=True):
        self.window = window
        self.custom = CUSTOM and sys.platform == "win32"
        set_icon(window)
        self.hwnd = None
        self.old_proc = None
        self.proc = None                 # ссылка, чтобы Python не удалил обработчик
        self.buttons_width = 0           # ширина кнопок справа: там полоса не «заголовок»
        self.can_resize = True

        if not self.custom:
            self.bar = None
            self.dot = None
            self.body = tk.Frame(window)
            self.body.pack(fill="both", expand=True)
            # Системный заголовок хотя бы тёмный (Windows 10 2004+ и 11).
            window.update_idletasks()
            dark_frame(window, custom=False)
            return

        scale = window.winfo_fpixels("1i") / 96
        self.height = int(HEIGHT * scale)
        self.bar = tk.Frame(window, bg=BAR_BG, height=self.height)
        self.bar.pack(fill="x", side="top")
        self.bar.pack_propagate(False)
        tk.Frame(window, bg=theme.BORDER, height=1).pack(fill="x", side="top")
        self.body = tk.Frame(window)
        self.body.pack(fill="both", expand=True)

        # Слева: значок, название, точка связи.
        self.icon_image = None
        self.icon_label = None
        try:
            from PIL import Image, ImageTk
            size = int(18 * scale)
            image = Image.open(paths.bundled("app.png")).resize((size, size), Image.LANCZOS)
            self.icon_image = ImageTk.PhotoImage(image, master=window)
            self.icon_label = tk.Label(self.bar, image=self.icon_image, bg=BAR_BG)
            self.icon_label.pack(side="left", padx=(10, 6))
        except Exception:
            tk.Frame(self.bar, bg=BAR_BG, width=10).pack(side="left")
        self.title_label = tk.Label(self.bar, text=window.title(), bg=BAR_BG, fg=theme.TEXT,
                                    font=theme.font(10, bold=True))
        self.title_label.pack(side="left")
        self.dot = None
        if status_dot:
            self.dot = tk.Canvas(self.bar, width=int(10 * scale), height=int(10 * scale),
                                 bg=BAR_BG, highlightthickness=0)
            self.dot_item = self.dot.create_oval(1, 1, int(9 * scale), int(9 * scale),
                                                 fill=DOT_OFF, outline="")
            self.dot.pack(side="left", padx=(10, 4))
            self.dot_text = tk.Label(self.bar, text=t("titlebar.offline"), bg=BAR_BG, fg=theme.MUTED,
                                     font=theme.font(9))
            self.dot_text.pack(side="left")

        # Справа: свернуть, развернуть, закрыть.
        width = int(46 * scale)
        self.close_button = self.flat_button("✕", CLOSE_HOVER, width, self.close)
        if maximize:
            self.max_button = self.flat_button("☐", BAR_HOVER, width, self.toggle_maximize)
        if minimize:
            self.flat_button("—", BAR_HOVER, width, window.iconify)
        if maximize:
            # Значок кнопки: ☐ развернуть, ❐ вернуть прежний размер.
            window.bind("<Configure>", lambda event: self.max_button.config(
                text="❐" if window.state() == "zoomed" else "☐")
                if event.widget is window else None, add="+")
        # Перетаскивание: щелчок по фону полосы, значку, названию или индикатору
        # (не по кнопкам) отдаём Windows как щелчок по заголовку. Нужно потому, что
        # мышь над этими элементами Windows считает «внутри Tk», и WM_NCHITTEST
        # окна-рамки до них не доходит. Двойной щелчок ловим сами (см. press).
        self.maximize = maximize
        self.last_press = (0, 0, 0)      # время и место прошлого щелчка
        for widget in self.drag_widgets():
            widget.bind("<ButtonPress-1>", self.press)

        window.update_idletasks()
        self.install()

    def drag_widgets(self):
        """Элементы полосы, за которые можно тянуть окно (кнопки сюда не входят)."""
        widgets = [self.bar, self.icon_label, self.title_label]
        if self.dot:
            widgets += [self.dot, self.dot_text]
        return [widget for widget in widgets if widget is not None]

    def press(self, event):
        """Нажатие левой кнопки на полосе: двойной щелчок — развернуть/вернуть,
        одиночный — Windows сама ведёт окно (перетаскивание, прижатие к краю)."""
        now = event.time
        last_time, last_x, last_y = self.last_press
        double = (0 <= now - last_time <= user32.GetDoubleClickTime()
                  and abs(event.x_root - last_x) <= 4 and abs(event.y_root - last_y) <= 4)
        self.last_press = (0, 0, 0) if double else (now, event.x_root, event.y_root)
        if double:
            if self.maximize:
                self.toggle_maximize()
            return "break"
        if self.hwnd:
            start_drag(self.hwnd)
        return "break"

    def flat_button(self, text, hover, width, command):
        frame = tk.Frame(self.bar, bg=BAR_BG, width=width, height=self.height)
        frame.pack(side="right")
        frame.pack_propagate(False)
        label = tk.Label(frame, text=text, bg=BAR_BG, fg=theme.TEXT, font=theme.font(10))
        label.pack(fill="both", expand=True)
        label.bind("<Enter>", lambda event: label.config(bg=hover))
        label.bind("<Leave>", lambda event: label.config(bg=BAR_BG))
        label.bind("<ButtonRelease-1>", lambda event: command()
                   if 0 <= event.x < label.winfo_width() and 0 <= event.y < label.winfo_height() else None)
        self.buttons_width += width
        return label

    # ---------- кнопки ----------

    def close(self):
        # Как системный крестик: окно само решает, что делать (protocol WM_DELETE_WINDOW).
        handler = self.window.protocol("WM_DELETE_WINDOW")
        if handler:
            self.window.tk.call(handler)
        else:
            self.window.destroy()

    def toggle_maximize(self):
        if not self.window.resizable()[0]:
            return
        self.window.state("normal" if self.window.state() == "zoomed" else "zoomed")

    # ---------- то, что меняется ----------

    def set_title(self, text):
        self.window.title(text)
        if self.bar:
            self.title_label.config(text=text)

    def set_connected(self, connected, text=None):
        if self.dot:
            self.dot.itemconfig(self.dot_item, fill=DOT_ON if connected else DOT_OFF)
            self.dot_text.config(text=text or t("titlebar.online" if connected else "titlebar.offline"))

    # ---------- Windows: убираем системную полосу ----------

    def install(self):
        try:
            self.hwnd = int(self.window.wm_frame(), 16)
        except (tk.TclError, ValueError):
            return
        self.can_resize = bool(self.window.resizable()[0])
        self.proc = WNDPROC(self.window_proc)
        self.old_proc = user32.SetWindowLongPtrW(self.hwnd, GWLP_WNDPROC,
                                                 ctypes.cast(self.proc, ctypes.c_void_p))
        dark_frame(self.window, custom=True)
        # Просим Windows заново посчитать рамку уже с нашим обработчиком.
        user32.SetWindowPos(self.hwnd, None, 0, 0, 0, 0,
                            SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)

    def frame_thickness(self):
        dpi = user32.GetDpiForWindow(self.hwnd) or 96
        return (user32.GetSystemMetricsForDpi(SM_CYFRAME, dpi) +
                user32.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi))

    def window_proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_NCCALCSIZE and wparam:
            params = ctypes.cast(lparam, ctypes.POINTER(NCCALCSIZE_PARAMS)).contents
            top = params.rgrc[0].top
            result = user32.CallWindowProcW(self.old_proc, hwnd, msg, wparam, lparam)
            # Боковые и нижнюю рамки Windows посчитала сама, верх возвращаем себе.
            # Развёрнутое окно Windows сдвигает за край экрана на толщину рамки.
            params.rgrc[0].top = top + (self.frame_thickness() if user32.IsZoomed(hwnd) else 0)
            return result
        if msg == WM_NCHITTEST:
            result = user32.CallWindowProcW(self.old_proc, hwnd, msg, wparam, lparam)
            if result != HTCLIENT:
                return result
            x = ctypes.c_short(lparam & 0xFFFF).value
            y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            zoomed = user32.IsZoomed(hwnd)
            if self.can_resize and not zoomed and y < rect.top + EDGE:
                if x < rect.left + EDGE * 2:
                    return HTTOPLEFT
                if x >= rect.right - EDGE * 2:
                    return HTTOPRIGHT
                return HTTOP
            # Дальше в координатах содержимого окна (без Tk: так надёжнее
            # внутри обработчика сообщений Windows).
            point = wintypes.POINT(x, y)
            user32.ScreenToClient(hwnd, ctypes.byref(point))
            client = wintypes.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(client))
            if 0 <= point.y < self.height and point.x < client.right - self.buttons_width:
                return HTCAPTION
            return result
        if msg == WM_NCDESTROY:
            user32.SetWindowLongPtrW(hwnd, GWLP_WNDPROC, self.old_proc)
        return user32.CallWindowProcW(self.old_proc, hwnd, msg, wparam, lparam)


def decorate(window, **options):
    """Полоса заголовка для окна. Возвращает TitleBar: его body — место для содержимого."""
    return TitleBar(window, **options)


def ask_string(title, prompt, parent, initialvalue=""):
    """Как simpledialog.askstring, но в окне с нашей полосой заголовка.
    Возвращает введённый текст или None (Отмена / Esc / крестик)."""
    top = tk.Toplevel(parent)
    top.title(title)
    top.resizable(False, False)
    if parent.winfo_viewable():
        top.transient(parent)
    content = decorate(top, minimize=False, maximize=False).body
    result = {"text": None}

    tk.Label(content, text=prompt, anchor="w", justify="left").pack(fill="x", padx=12, pady=(12, 4))
    entry = tk.Entry(content, width=44)
    entry.insert(0, initialvalue or "")
    entry.pack(fill="x", padx=12)
    entry.select_range(0, "end")

    def ok(event=None):
        result["text"] = entry.get()
        top.destroy()

    buttons = tk.Frame(content)
    buttons.pack(fill="x", padx=12, pady=12)
    tk.Button(buttons, text=t("common.ok"), command=ok).pack(side="right")
    tk.Button(buttons, text=t("common.cancel"), command=top.destroy).pack(side="right", padx=6)
    top.bind("<Return>", ok)
    top.bind("<Escape>", lambda event: top.destroy())

    # По центру над родительским окном.
    top.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - top.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - top.winfo_reqheight()) // 3
    top.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    entry.focus_force()
    top.grab_set()
    parent.wait_window(top)
    return result["text"]
