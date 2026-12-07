# Язык интерфейса программы (надписи окон, меню, сообщений).
#
# Все надписи лежат в файлах lang/ui_<код>.json: {"ключ": "текст", ...}.
#   - ui_en.json — эталон: новая строка сначала добавляется в него, остальные
#     языки переводятся с него. Если строки нет в выбранном языке, берётся английская.
#   - Свой язык можно добавить без правки программы: положите файл ui_<код>.json
#     в папку %APPDATA%\<APP_NAME>\lang (например ui_uk.json). Он сам появится в
#     «Настройки → Язык интерфейса». Название языка — строка "language.name".
#   - Испорченный файл (не JSON, нет нужных строк) программу не роняет: в журнал
#     пишется причина, а язык не используется.
#
# В тексте бывают подстановки в фигурных скобках: {nick}, {n}, {app}… Их не переводят:
# программа вставляет туда ник, число, название программы и т. п.
#
# Язык интерфейса не связан с языками перевода чата.

import ctypes
import json
import os
import re

import paths

ENGLISH = "en"
# Языки, которые идут с программой (переводы сделаны ИИ, поправки приветствуются).
BUILT_IN = ["en", "ru", "es", "zh", "ja"]
# Основной шрифт для языков, которым нужен свой (иероглифы).
FONTS = {"zh": "Microsoft YaHei UI", "ja": "Yu Gothic UI"}
# Язык Windows (первичный код LANGID) -> язык интерфейса.
WINDOWS_LANGUAGES = {0x19: "ru", 0x09: "en", 0x0A: "es", 0x04: "zh", 0x11: "ja"}
FIELD = re.compile(r"\{(\w*)\}")

_english = {}
_current = {}
_code = ENGLISH
_loaded = False          # язык уже включали (чтобы не читать файлы на каждой надписи)


def bundled_folder():
    return paths.bundled("lang")


def user_folder():
    return os.path.join(paths.DATA, "lang")


def read_file(path):
    """Файл языка -> словарь строк. Испорченный файл -> ValueError с причиной."""
    with open(path, encoding="utf-8-sig") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise ValueError("ожидался объект JSON {\"ключ\": \"текст\"}")
    strings = {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}
    if "language.name" not in strings:
        raise ValueError("нет строки language.name (название языка)")
    return strings


def files():
    """{код: путь} всех файлов языков. Файл игрока главнее встроенного с тем же кодом."""
    found = {}
    for folder in (bundled_folder(), user_folder()):
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            match = re.fullmatch(r"ui_([A-Za-z]{2,3}(?:-[A-Za-z]{2,4})?)\.json", name)
            if match:
                found[match.group(1).lower()] = os.path.join(folder, name)
    return found


def load_language(code):
    """Строки языка code или None (нет файла / испорчен — причина в журнал)."""
    path = files().get(code)
    if not path:
        return None
    try:
        strings = read_file(path)
    except (OSError, ValueError) as error:
        print(f"Файл языка интерфейса {path} не подходит: {error}")
        # Испорчен файл игрока — пробуем встроенный с тем же кодом.
        builtin = os.path.join(bundled_folder(), f"ui_{code}.json")
        if os.path.abspath(path) != os.path.abspath(builtin) and os.path.exists(builtin):
            try:
                return read_file(builtin)
            except (OSError, ValueError):
                return None
        return None
    if _english and not (set(strings) - {"language.name"}) & set(_english):
        print(f"Файл языка интерфейса {path} не подходит: в нём нет ни одной строки программы")
        return None
    return strings


def available():
    """{код: название языка на нём самом} — для меню выбора языка."""
    result = {}
    for code in sorted(files(), key=lambda c: (BUILT_IN.index(c) if c in BUILT_IN else 99, c)):
        strings = _english if code == ENGLISH and _english else load_language(code)
        if strings:
            result[code] = strings.get("language.name", code)
    return result


def language_for_langid(langid):
    """Код языка Windows (LANGID) -> язык интерфейса или None, если такого у нас нет.
    0x0419 — русский, 0x0411 — японский, 0x0804 — китайский (упрощённый)…"""
    return WINDOWS_LANGUAGES.get(langid & 0x3FF)


def windows_language():
    """Язык интерфейса по языку Windows: поддерживаемый — он, иначе английский."""
    try:
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except Exception:
        return ENGLISH
    code = language_for_langid(langid) or ENGLISH
    return code if code in files() else ENGLISH


def initial_language(settings):
    """Какой язык включить при запуске.
    - выбранный раньше (settings.json "ui_language");
    - у тех, кто пользовался программой до b0.8 (настройки уже есть), — русский:
      раньше интерфейс был только русским;
    - иначе — по языку Windows."""
    if settings.get("ui_language"):
        return settings["ui_language"]
    if settings:
        return "ru"
    return windows_language()


def set_language(code):
    """Включает язык. Нет такого или файл испорчен — английский. Возвращает код."""
    global _english, _current, _code, _loaded
    _loaded = True
    try:
        _english = read_file(os.path.join(bundled_folder(), "ui_en.json"))
    except (OSError, ValueError) as error:
        print("Нет английского файла интерфейса:", error)
        _english = {}
    strings = _english if code == ENGLISH else load_language(code)
    if strings is None:
        code, strings = ENGLISH, _english
    _current, _code = strings, code
    return code


def language():
    return _code


def font_family():
    """Свой шрифт для китайского и японского или None."""
    return FONTS.get(_code)


class _Keep(dict):
    """Неизвестная подстановка остаётся как есть: {nick}."""

    def __missing__(self, key):
        return "{" + key + "}"


def t(key, /, **values):
    """Надпись по ключу на выбранном языке. values — подстановки {nick}, {n}…"""
    if not _loaded:
        set_language(_code)
    text = _current.get(key) or _english.get(key) or key
    if "{app}" in text:
        # {app} — название программы (paths.APP_NAME): переименование не требует правки переводов.
        values = {"app": paths.APP_NAME, **values}
    if values:
        try:
            return text.format_map(_Keep(values))
        except (ValueError, IndexError):
            english = _english.get(key, key)
            try:
                return english.format_map(_Keep(values))
            except (ValueError, IndexError):
                return english
    return text


def standard_text(text, key):
    """Текст из профиля игры, который мог прийти из профиля по умолчанию (например,
    предупреждение про античит). Если он совпадает с текстом ключа key в любом встроенном
    языке — игрок его не менял, показываем на языке интерфейса: t(key).
    Свой текст игрока (или пустой) возвращается как есть."""
    if not text:
        return text
    wanted = text.strip()
    for code in BUILT_IN:
        try:
            strings = read_file(os.path.join(bundled_folder(), f"ui_{code}.json"))
        except (OSError, ValueError):
            continue
        if strings.get(key, "").strip() == wanted:
            return t(key)
    return text


def fields(text):
    """Подстановки в строке: {'nick', 'n'}."""
    return set(FIELD.findall(text))
