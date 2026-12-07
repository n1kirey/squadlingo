# Список языков чата (на них переводим и с них), не путать с языком интерфейса.
# Ключ: короткий код языка. Значение: (метка в окне, ключ названия в файлах lang/ui_*.json).
# Чтобы добавить язык, допишите строку, например: "it": ("IT", "lang.it"),
# и строку "lang.it" в файлы языков интерфейса.
from ui import t

LANGUAGES = {
    "ru": ("RU", "lang.ru"),
    "uk": ("UA", "lang.uk"),
    "en": ("EN", "lang.en"),
    "zh": ("ZH", "lang.zh"),
    "ja": ("JA", "lang.ja"),
    "ko": ("KO", "lang.ko"),
    "de": ("DE", "lang.de"),
    "pl": ("PL", "lang.pl"),
    "tr": ("TR", "lang.tr"),
    "es": ("ES", "lang.es"),
    "fr": ("FR", "lang.fr"),
    "pt": ("PT", "lang.pt"),
}


def label(code):
    """Метка для окна: 'pl' -> 'PL'. Неизвестный язык -> '??'."""
    if code in LANGUAGES:
        return LANGUAGES[code][0]
    if code:
        return code.upper()
    return "??"


def name(code):
    """Название языка на языке интерфейса: 'pl' -> 'польский' / 'Polish'."""
    if code in LANGUAGES:
        return t(LANGUAGES[code][1])
    return code
