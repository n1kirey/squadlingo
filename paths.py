# Где программа берёт свои файлы и где хранит ваши.
#
#   BUNDLE — файлы самой программы (профили по умолчанию, языки, значок).
#            У собранной программы они лежат внутри папки _internal,
#            при запуске из исходников — рядом с main.py.
#   DATA   — ваши настройки: %APPDATA%\<APP_NAME>. Здесь профили игр (клавиши, области
#            чата, вывод), фразы, словарь сленга, журналы и результаты сравнений.
#            Новые версии программы берут настройки отсюда же, поэтому
#            при обновлении ничего не теряется.

import os
import shutil
import sys

VERSION = "v1.0.0"

# ---------- название программы: менять только здесь ----------
# Из него берутся заголовки окон, имя exe и папок сборки (app.spec читает его отсюда),
# папка настроек в %APPDATA%, имена zip, журнал, User-Agent и надписи с {app}.
APP_NAME = "Squadlingo"
# Подзаголовок: README, свойства exe (FileDescription), окно «О программе».
APP_SUBTITLE = "Game Chat Translator"
# Репозиторий на GitHub: страница ошибок (Issues) и проверка обновлений (Releases).
REPO = "n1kirey/squadlingo"
# Первое (рабочее) название: его папка настроек копируется в новую, из него же «соль» ключей.
FIRST_NAME = "TGC"
# Старые названия папки настроек: при переименовании их содержимое копируется в новую.
OLD_DATA_NAMES = [FIRST_NAME]
# Журнал программы и переменные окружения для служебных проверок.
LOG_NAME = APP_NAME.lower() + ".log"
ENV_PREFIX = APP_NAME.upper() + "_"


def env(name):
    """Имя переменной окружения программы: env("SELFTEST_LANG") -> SQUADLINGO_SELFTEST_LANG."""
    return ENV_PREFIX + name


if getattr(sys, "frozen", False):                 # запущена собранная программа (exe)
    BUNDLE = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
else:
    BUNDLE = os.path.dirname(os.path.abspath(__file__))

APPDATA = os.environ.get("APPDATA") or os.path.expanduser("~")
DATA = os.path.join(APPDATA, APP_NAME)
PROFILES = os.path.join(DATA, "profiles")
LOGS = os.path.join(DATA, "logs")
RESULTS = os.path.join(DATA, "results")
SETTINGS = os.path.join(DATA, "settings.json")    # общее: какая игра выбрана последней

# Общий словарь сленга (действует во всех играх).
COMMON_SLANG = "common_slang.json"
# Копия словарей перед переходом на слои сленга (b0.5).
BACKUP_B04 = os.path.join(DATA, "backup_b0.4")

# Порядок игр в меню: эти сначала, остальные — по алфавиту.
KNOWN_ORDER = ["war_thunder.json", "helldivers_2.json"]


def bundled(*parts):
    """Путь к файлу самой программы."""
    return os.path.join(BUNDLE, *parts)


def flavor():
    """Какая это сборка: "full" (с распознаванием экрана), "lite" (без него)
    или "source" (запуск из исходников). Записывается при сборке в build.json."""
    import json
    try:
        with open(bundled("build.json"), encoding="utf-8") as file:
            return json.load(file).get("flavor", "source")
    except (OSError, ValueError, AttributeError):
        return "source"


def is_game_profile(name):
    """Профиль игры — любой .json в profiles, кроме фраз, сленга и общего словаря."""
    return (name.endswith(".json") and not name.endswith("_phrases.json")
            and not name.endswith("_slang.json") and name != COMMON_SLANG)


def games(folder=None):
    """Игры по файлам профилей: {название: имя файла}. Новая игра = новый JSON-файл
    в папке profiles (PROFILES) с полем "name"."""
    import json
    folder = folder or PROFILES
    found = {}
    try:
        names = sorted(os.listdir(folder),
                       key=lambda n: (KNOWN_ORDER.index(n) if n in KNOWN_ORDER else 99, n))
    except OSError:
        return {}
    for name in names:
        if not is_game_profile(name):
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as file:
                profile = json.load(file)
        except (OSError, ValueError):
            continue
        if isinstance(profile, dict) and profile.get("name"):
            found[profile["name"]] = name
    return found


def backup_slang():
    """Один раз перед переходом на слои сленга: копия всех словарей сленга игрока
    в папку backup_b0.4 (BACKUP_B04). Уже сделанную копию не перезаписываем."""
    if os.path.isdir(BACKUP_B04) or not os.path.isdir(PROFILES):
        return False
    files = [n for n in os.listdir(PROFILES) if n.endswith("_slang.json") and n != COMMON_SLANG]
    if not files:
        return False
    os.makedirs(BACKUP_B04)
    for name in files:
        shutil.copy2(os.path.join(PROFILES, name), os.path.join(BACKUP_B04, name))
    return True


def migrate_old_data(appdata=None, data=None):
    """Программу переименовали: папки настроек с новым именем ещё нет, а со старым есть.
    Копируем старую папку целиком (профили, фразы, сленг, ключи, переводчики, журналы).
    Старая папка остаётся как есть — на случай возврата к прошлой версии.
    Возвращает путь, откуда скопировали, или None."""
    appdata = appdata or APPDATA
    data = data or DATA
    if os.path.exists(data):
        return None
    for name in OLD_DATA_NAMES:
        old = os.path.join(appdata, name)
        if os.path.normcase(os.path.abspath(old)) != os.path.normcase(os.path.abspath(data)) \
                and os.path.isdir(old):
            shutil.copytree(old, data)
            return old
    return None


def prepare():
    """При первом запуске создаёт папку настроек (DATA) и копирует туда профили по умолчанию.
    Уже существующие файлы не трогает: ваши настройки не перезаписываются.
    Перед появлением общего словаря сленга делает копию ваших словарей."""
    migrate_old_data()
    for folder in (DATA, PROFILES, LOGS, RESULTS):
        os.makedirs(folder, exist_ok=True)
    if not os.path.exists(os.path.join(PROFILES, COMMON_SLANG)):
        backup_slang()
    defaults = bundled("profiles")
    for name in os.listdir(defaults):
        target = os.path.join(PROFILES, name)
        if not os.path.exists(target):
            shutil.copy(os.path.join(defaults, name), target)
    add_new_common_slang()


# Новые записи общего словаря сленга по версиям. У тех, кто ставил программу раньше, общий словарь
# уже лежит в %APPDATA%: эти записи добавляются в него один раз (если такого сокращения ещё нет).
# Если игрок потом удалит запись, она больше не вернётся.
NEW_COMMON_SLANG = {"b0.9": ["dc", "ds", "vc", "mic"]}


def add_new_common_slang():
    """Добавляет в общий словарь игрока новые стандартные записи (один раз). Возвращает, сколько добавлено."""
    import json

    import slang
    try:
        with open(SETTINGS, encoding="utf-8") as file:
            settings = json.load(file)
    except (OSError, ValueError):
        settings = {}
    done = set(settings.get("common_slang_added", []))
    todo = [key for keys in NEW_COMMON_SLANG.values() for key in keys if key not in done]
    if not todo:
        return 0
    target = os.path.join(PROFILES, COMMON_SLANG)
    try:
        mine = slang.load(target)
        standard = slang.load(bundled("profiles", COMMON_SLANG))
    except (OSError, ValueError):
        return 0                       # испорченный словарь не трогаем
    mine, added = slang.merge(mine, {key: standard[key] for key in todo if key in standard})
    if added:
        slang.save(target, mine)
    if os.path.exists(SETTINGS):
        # Нового settings.json здесь не создаём: по его отсутствию main.py узнаёт первый запуск
        # (язык интерфейса берётся из Windows). У нового игрока словарь и так свежий.
        settings["common_slang_added"] = sorted(done | set(todo))
        with open(SETTINGS, "w", encoding="utf-8") as file:
            json.dump(settings, file, ensure_ascii=False, indent=4)
    return added


def profile_path(game):
    return os.path.join(PROFILES, games().get(game, "war_thunder.json"))
