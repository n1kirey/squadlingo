# Оформление «Тёмный минимализм»: все цвета и шрифты программы в одном месте.
# Хотите другой оттенок — меняйте здесь, остальные файлы берут цвета отсюда.

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import ui

# ---------- цвета ----------
BG = "#14161a"            # фон окон
SURFACE = "#1d2026"       # кнопки, поля ввода, панели
SURFACE_HOVER = "#272b33" # кнопка под мышью
BORDER = "#2b2f37"        # тонкие линии и рамки
TEXT = "#e8eaee"          # основной текст
MUTED = "#8b919c"         # мелкий серый текст: язык, оригинал, подсказки
ACCENT = "#5b9cf5"        # голубой акцент: ники союзников, ссылки, выделение
ENEMY = "#f08a7e"         # ник противника (приглушённый красный)
OWN = "#6fcf97"           # ваш ник
MENTION = "#1c2b44"       # тихая подсветка строки, когда пишут вам (оттенок акцента)
WARN = "#e0b050"          # пометки вроде «язык не определён»
ERROR = "#f07a6e"         # ошибки
OK = "#6fcf97"            # «работает»
BANNER = "#ff8c00"        # оранжевая полоса «оверлей включён с телефона»
BANNER_TEXT = "#000000"

# Высота кнопок не меньше 44 пикселей: отступ сверху и снизу внутри кнопки.
BUTTON_PAD_Y = 11
BUTTON_PAD_X = 14

_families = {}   # язык интерфейса -> найденный шрифт


def family():
    """Шрифт: для китайского и японского — свой (ui.FONTS: Microsoft YaHei UI,
    Yu Gothic UI), иначе Inter, если он установлен, иначе Segoe UI (есть в любой Windows)."""
    language = ui.language()
    if language not in _families:
        installed = set(tkfont.families())
        wanted = [ui.font_family()] if ui.font_family() else []
        _families[language] = next((name for name in wanted + ["Inter", "Segoe UI"] if name in installed),
                                   "TkDefaultFont")
    return _families[language]


def size(window, width, height):
    """Размер окна «ШxВ» с учётом масштаба экрана Windows (125%, 150%…):
    шрифты растут вместе с масштабом, значит и окно должно."""
    scale = max(window.winfo_fpixels("1i") / 96, 1.0)
    return f"{int(width * scale)}x{int(height * scale)}"


def font(size, bold=False):
    return tkfont.Font(family=family(), size=size, weight="bold" if bold else "normal")


def apply(root):
    """Включает тёмную тему для всех окон программы. Вызывается один раз
    сразу после создания главного окна, до создания остальных элементов."""
    name = family()
    options = {
        "*Font": (name, 10),
        "*Background": BG,
        "*Foreground": TEXT,
        "*activeBackground": SURFACE_HOVER,
        "*activeForeground": TEXT,
        "*highlightThickness": 0,
        "*highlightBackground": BG,
        "*selectBackground": ACCENT,
        "*selectForeground": BG,
        "*insertBackground": TEXT,
        "*disabledForeground": MUTED,
        "*Button.background": SURFACE,
        "*Button.relief": "flat",
        "*Button.borderWidth": 0,
        "*Button.padX": BUTTON_PAD_X,
        "*Button.padY": BUTTON_PAD_Y,
        "*Button.cursor": "hand2",
        "*Menubutton.background": SURFACE,
        "*Menubutton.relief": "flat",
        "*Menubutton.borderWidth": 0,
        "*Menubutton.padX": BUTTON_PAD_X,
        "*Menubutton.padY": BUTTON_PAD_Y,
        "*Menubutton.cursor": "hand2",
        "*Menu.background": SURFACE,
        "*Menu.activeBackground": ACCENT,
        "*Menu.activeForeground": BG,
        "*Menu.relief": "flat",
        "*Menu.borderWidth": 1,
        "*Entry.background": SURFACE,
        "*Entry.relief": "flat",
        "*Entry.highlightThickness": 1,
        "*Entry.highlightColor": ACCENT,
        "*Entry.highlightBackground": BORDER,
        "*Text.background": BG,
        "*Text.relief": "flat",
        "*Text.borderWidth": 0,
        "*Checkbutton.selectColor": SURFACE,
        "*Radiobutton.selectColor": SURFACE,
        "*Labelframe.foreground": MUTED,
        "*Labelframe.relief": "solid",
        "*Labelframe.borderWidth": 1,
        "*TCombobox*Listbox.background": SURFACE,
        "*TCombobox*Listbox.foreground": TEXT,
        "*TCombobox*Listbox.selectBackground": ACCENT,
        "*TCombobox*Listbox.selectForeground": BG,
    }
    for key, value in options.items():
        root.option_add(key, value)
    root.configure(bg=BG)

    # Элементы ttk (выпадающие списки, таблицы, полосы прокрутки).
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=TEXT, fieldbackground=SURFACE,
                    bordercolor=BORDER, lightcolor=SURFACE, darkcolor=SURFACE,
                    troughcolor=BG, arrowcolor=TEXT, font=(name, 10))
    style.configure("TCombobox", padding=8, arrowsize=14, background=SURFACE, arrowcolor=TEXT)
    style.map("TCombobox", fieldbackground=[("readonly", SURFACE)],
              foreground=[("readonly", TEXT)], selectbackground=[("readonly", SURFACE)],
              selectforeground=[("readonly", TEXT)], background=[("active", SURFACE_HOVER)])
    style.configure("Treeview", background=BG, fieldbackground=BG, foreground=TEXT,
                    rowheight=30, borderwidth=0)
    style.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", BG)])
    style.configure("Treeview.Heading", background=SURFACE, foreground=MUTED, relief="flat", padding=6)
    style.map("Treeview.Heading", background=[("active", SURFACE_HOVER)])
    style.configure("Vertical.TScrollbar", background=SURFACE, troughcolor=BG,
                    bordercolor=BG, arrowcolor=MUTED, gripcount=0)
    style.map("Vertical.TScrollbar", background=[("active", SURFACE_HOVER)])
