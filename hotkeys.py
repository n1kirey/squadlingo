# Глобальные горячие клавиши Windows.
#
# Используется стандартная функция Windows RegisterHotKey: программа просит
# систему сообщать ей о нажатии нужного сочетания. Это не перехват клавиатуры
# и не вмешательство в игру: мы ничего не нажимаем за игрока и не читаем
# остальные клавиши. Минус: зарегистрированное сочетание перестаёт доходить
# до игры, поэтому выбирайте клавишу, которая в игре не используется
# (не T: в War Thunder на ней быстрые фразы).
#
# Клавиши записываются строкой: "F8", "Ctrl+Alt+Q", "Shift+F2".

import ctypes
import threading
from ctypes import wintypes
from ui import t

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000

MODIFIERS = {"ctrl": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT}

# Клавиши, которые нельзя занимать без Ctrl или Alt: они нужны в игре и в чате.
FORBIDDEN_ALONE = {"ENTER", "ESC", "SPACE", "TAB"}

SPECIAL_KEYS = {"PAUSE": 0x13, "INSERT": 0x2D, "HOME": 0x24, "END": 0x23,
                "PAGEUP": 0x21, "PAGEDOWN": 0x22}


def parse(text):
    """'Ctrl+Alt+R' -> (модификаторы, код клавиши). Запрещённое -> ValueError с причиной."""
    parts = [p.strip() for p in text.split("+") if p.strip()]
    if not parts:
        raise ValueError(t("keys.empty"))
    mods = 0
    for part in parts[:-1]:
        if part.lower() not in MODIFIERS:
            raise ValueError(t("keys.bad_modifier", key=part))
        mods |= MODIFIERS[part.lower()]

    key = parts[-1].upper()
    strong = mods & (MOD_CONTROL | MOD_ALT)   # Ctrl или Alt есть в сочетании

    if len(key) == 1 and key.isalnum():
        # Буква или цифра одна (или с одним Shift) печатается в чате и нужна игре.
        if not strong:
            raise ValueError(t("keys.single_letter" if key.isalpha() else "keys.single_digit", key=key))
        vk = ord(key)
    elif key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        vk = 0x70 + int(key[1:]) - 1        # F1..F24
    elif key in SPECIAL_KEYS:
        vk = SPECIAL_KEYS[key]
    elif key in FORBIDDEN_ALONE:
        raise ValueError(t("keys.reserved", key=parts[-1]))
    else:
        raise ValueError(t("keys.unsupported", key=parts[-1]))
    return mods, vk


def tk_sequence(text):
    """Та же клавиша в виде, понятном окну tkinter: 'Ctrl+Alt+Q' -> '<Control-Alt-q>'."""
    parts = [p.strip() for p in text.split("+") if p.strip()]
    names = {"ctrl": "Control", "alt": "Alt", "shift": "Shift"}
    key = parts[-1]
    key_names = {"PAGEUP": "Prior", "PAGEDOWN": "Next", "PAUSE": "Pause", "INSERT": "Insert",
                 "HOME": "Home", "END": "End"}
    if key.upper() in key_names:
        key = key_names[key.upper()]
    elif len(key) == 1:
        key = key.lower()
    else:
        key = key.upper()   # F11
    return "<" + "-".join([names[p.lower()] for p in parts[:-1]] + [key]) + ">"


class HotkeyService:
    """Держит горячие клавиши в отдельном потоке. Можно перезапустить с новыми клавишами."""

    def __init__(self, callback):
        """callback(имя, окно_которое_было_активным) вызывается из фонового потока."""
        self.callback = callback
        self.thread = None
        self.thread_id = None

    def start(self, bindings):
        """bindings: {"reply": "F8", "phrases": "F9"}.
        Возвращает {имя: текст ошибки} для клавиш, которые занять не удалось."""
        self.stop()
        errors = {}
        ready = threading.Event()

        def loop():
            self.thread_id = kernel32.GetCurrentThreadId()
            names = {}
            for number, (name, text) in enumerate(bindings.items(), start=1):
                try:
                    mods, vk = parse(text)
                except ValueError as error:
                    errors[name] = f"{text}: {error}"
                    continue
                if user32.RegisterHotKey(None, number, mods | MOD_NOREPEAT, vk):
                    names[number] = name
                else:
                    errors[name] = t("keys.busy", key=text)
            ready.set()

            message = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == WM_HOTKEY and message.wParam in names:
                    previous = user32.GetForegroundWindow()
                    self.callback(names[message.wParam], previous)
            # Поток завершается: отдаём клавиши обратно Windows.
            for number in names:
                user32.UnregisterHotKey(None, number)

        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()
        ready.wait(2)
        return errors

    def stop(self):
        """Освобождает клавиши (перед сменой или при выходе)."""
        if self.thread and self.thread.is_alive() and self.thread_id:
            user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
            self.thread.join(2)
        self.thread = None
        self.thread_id = None


def bring_to_front(hwnd):
    """Делает окно активным (наше окно или, после ответа, снова окно игры)."""
    if hwnd:
        user32.SetForegroundWindow(hwnd)
