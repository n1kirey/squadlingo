# Окно «Настройки → Горячие клавиши…».
# Нажимаете «Изменить», затем нужную клавишу или сочетание: программа его запоминает.

import tkinter as tk

import hotkeys
import theme
import titlebar
from ui import t

# (имя, ключ надписи в lang/ui_*.json, клавиша по умолчанию)
FUNCTIONS = [
    ("reply", "hotkey.reply", "F8"),
    ("phrases", "hotkey.phrases", "F9"),
    ("compact", "hotkey.compact", "F11"),
    ("read_once", "hotkey.read_once", "F10"),
]

# Как tkinter называет клавиши -> как их пишем мы.
TK_NAMES = {"Prior": "PageUp", "Next": "PageDown", "Pause": "Pause", "Insert": "Insert",
            "Home": "Home", "End": "End", "Return": "Enter", "Escape": "Esc",
            "space": "Space", "Tab": "Tab"}
MODIFIER_KEYS = {"Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R",
                 "Win_L", "Win_R", "Meta_L", "Meta_R", "Caps_Lock"}


def key_from_event(event):
    """Нажатие клавиши -> строка вроде 'Ctrl+Alt+Q'. Только модификатор -> None."""
    if event.keysym in MODIFIER_KEYS:
        return None
    parts = []
    if event.state & 0x4:
        parts.append("Ctrl")
    if event.state & 0x20000:       # Alt в tkinter для Windows
        parts.append("Alt")
    if event.state & 0x1:
        parts.append("Shift")
    key = event.keysym
    if key in TK_NAMES:
        key = TK_NAMES[key]
    elif len(key) == 1:
        key = key.upper()
    elif key.startswith("F") and key[1:].isdigit():
        pass
    else:
        # Буква при зажатом Ctrl иногда приходит без keysym: берём код клавиши.
        if 65 <= event.keycode <= 90 or 48 <= event.keycode <= 57:
            key = chr(event.keycode)
    return "+".join(parts + [key])


class HotkeySettings:
    def __init__(self, root, current, on_save):
        """current: {"reply": "F8", "phrases": "F9", "compact": "F11"}.
        on_save(новые_клавиши) -> ({имя: ошибка}, итоговые_клавиши): ошибки для клавиш,
        которые Windows не дала занять (для них остаются прежние)."""
        self.values = {name: current.get(name, default) for name, _, default in FUNCTIONS}
        self.on_save = on_save
        self.recording = None

        self.top = tk.Toplevel(root)
        self.top.title(t("hotkeys.title"))
        self.top.resizable(False, False)
        # Своя полоса заголовка; содержимое окна кладём в self.content.
        self.titlebar = titlebar.decorate(self.top, minimize=False, maximize=False)
        self.content = self.titlebar.body

        tk.Label(self.content, text=t("hotkeys.intro"),
                 fg=theme.MUTED).grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(12, 8))
        self.key_labels, self.error_labels = {}, {}
        for row, (name, title, _) in enumerate(FUNCTIONS, start=1):
            tk.Label(self.content, text=t(title), anchor="w").grid(row=row * 2 - 1, column=0, sticky="w", padx=12)
            label = tk.Label(self.content, text=self.values[name], width=16, anchor="w",
                             font=theme.font(12, bold=True), fg=theme.ACCENT)
            label.grid(row=row * 2 - 1, column=1, sticky="w")
            self.key_labels[name] = label
            tk.Button(self.content, text=t("hotkeys.change"),
                      command=lambda n=name: self.record(n)).grid(row=row * 2 - 1, column=2, padx=8, pady=4)
            error = tk.Label(self.content, text="", fg=theme.ERROR, anchor="w", justify="left", wraplength=480)
            error.grid(row=row * 2, column=0, columnspan=4, sticky="w", padx=12)
            self.error_labels[name] = error

        tk.Label(self.content, fg=theme.MUTED, justify="left", wraplength=640,
                 text=t("hotkeys.rules")).grid(row=10, column=0, columnspan=4, sticky="w", padx=12, pady=(8, 4))

        buttons = tk.Frame(self.content)
        buttons.grid(row=11, column=0, columnspan=4, sticky="e", padx=12, pady=12)
        tk.Button(buttons, text=t("common.cancel"), command=self.top.destroy).pack(side="left", padx=6)
        tk.Button(buttons, text=t("common.save"), command=self.save).pack(side="left")

        self.top.bind("<KeyPress>", self.key_pressed)

    def record(self, name):
        self.recording = name
        self.key_labels[name].config(text=t("hotkeys.press"), fg=theme.WARN)
        self.error_labels[name].config(text="")
        self.top.focus_force()

    def key_pressed(self, event):
        if not self.recording:
            return
        key = key_from_event(event)
        if key is None:
            return "break"              # пока зажат только Ctrl/Alt/Shift
        name, self.recording = self.recording, None
        problem = self.check(name, key)
        if problem:
            self.error_labels[name].config(text=problem)
        else:
            self.values[name] = key
        self.key_labels[name].config(text=self.values[name], fg=theme.ACCENT)
        return "break"

    def check(self, name, key):
        """Причина, почему клавишу нельзя взять, или None."""
        try:
            hotkeys.parse(key)
        except ValueError as error:
            return f"{key}: {error}"
        for other, value in self.values.items():
            if other != name and value.lower() == key.lower():
                title = next(k for n, k, _ in FUNCTIONS if n == other)
                return t("hotkeys.taken", key=key, function=t(title))
        return None

    def save(self):
        errors, final = self.on_save(dict(self.values))
        if errors:
            # Windows не дала занять: показываем, окно не закрываем.
            self.values = dict(final)
            for name, text in errors.items():
                self.error_labels[name].config(text=t("hotkeys.kept", error=text))
                self.key_labels[name].config(text=self.values[name])
            return
        self.top.destroy()
