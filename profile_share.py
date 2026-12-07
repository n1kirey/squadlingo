# Экспорт и импорт профилей игр: «Игра ▾ → Экспорт профиля… / Импорт профиля…».
#
# Файл профиля (.squadlingo, расширение — из paths.APP_NAME) — это zip-архив с JSON-файлами:
#   profile.json  — профиль игры (источник чата, процесс, клавиши, метки…);
#   phrases.json  — свои фразы;
#   slang.json    — словарь сленга этой игры;
#   format.json   — пометка формата и версия программы.
# Файлы прежнего формата (расширение и пометка из первого названия программы) тоже открываются.
#
# В экспорт НЕ попадают: ключи переводчиков (они вообще не в профиле), ваш ник,
# слова подсветки, чёрный список, адрес локальной модели, путь к лог-файлу,
# положение окон и оверлея, согласие про античит. Память «игрок → язык»
# хранится только в памяти программы и в файлы не пишется.
#
# Импорт: чужой файл — это только данные, из него ничего не выполняется.
#   - размер файла и каждого файла внутри ограничен, лишние файлы и пути
#     («папка/файл», «..») — отказ;
#   - из профиля берутся только известные поля, у каждого проверяется тип и размер,
#     адрес War Thunder — только этот компьютер (127.0.0.1 / localhost);
#   - шаблоны строк проверяются на ошибки и на «зависание» (regex_check);
#   - записываем только в папку профилей, имена файлов придумываем сами.

import datetime
import json
import math
import os
import re
import shutil
import zipfile

import paths
import regex_check
from ui import t

EXTENSION = "." + paths.APP_NAME.lower()
MARK = "format.json"
FORMAT = "game-profile"
# Прежний формат: .<старое имя>game с пометкой <старое имя>game.json — импорт работает и для них.
OLD_EXTENSIONS = ["." + name.lower() + "game" for name in paths.OLD_DATA_NAMES]
OLD_MARKS = {name.lower() + "game.json": name.lower() + "game" for name in paths.OLD_DATA_NAMES}
PATTERNS = " ".join("*" + ext for ext in [EXTENSION] + OLD_EXTENSIONS)   # для окна «Открыть»
MAX_FILE = 2 * 1024 * 1024          # весь файл профиля
MAX_PART = 1024 * 1024              # один файл внутри архива (после распаковки)
ALLOWED = {MARK, "profile.json", "phrases.json", "slang.json", *OLD_MARKS}

SOURCE_TYPES = ("war_thunder_localhost", "screen", "log_file")
LOG_ENCODINGS = ("utf-8", "utf-8-sig", "cp1251", "utf-16", "cp866", "latin-1")
HOTKEY_NAMES = ("reply", "phrases", "compact", "read_once")
DEFAULT_URL = "http://127.0.0.1:8111"

# Поля профиля, которые остаются у игрока при замене профиля импортом.
PERSONAL = ("my_nick", "mention", "blacklist", "display", "local_model",
            "screen_warning_accepted", "back_translation")


class ImportProblem(Exception):
    """Файл нельзя импортировать. Текст — понятная причина."""


# ---------- экспорт ----------

def exportable(profile):
    """Копия профиля без личного и без того, что относится только к этому компьютеру."""
    result = json.loads(json.dumps(profile))          # глубокая копия
    for key in PERSONAL + ("phrases_file", "slang_file"):
        result.pop(key, None)
    log = result.get("source", {}).get("log")
    if isinstance(log, dict):
        log["path"] = ""
    return result


def export(profile, phrases_items, slang_items, target, version=""):
    """Записывает файл профиля (EXTENSION)."""
    data = {
        MARK: {"format": FORMAT, "version": 1, "program": version},
        "profile.json": exportable(profile),
        "phrases.json": phrases_items,
        "slang.json": slang_items,
    }
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, value in data.items():
            archive.writestr(name, json.dumps(value, ensure_ascii=False, indent=2))


# ---------- импорт: чтение и проверка ----------

def read_package(path, check_patterns=True):
    """Читает и проверяет файл. Возвращает {"profile", "phrases", "slang", "summary"}.
    Любая проблема -> ImportProblem с причиной."""
    try:
        size = os.path.getsize(path)
    except OSError as error:
        raise ImportProblem(t("share.cant_open", error=error))
    if size > MAX_FILE:
        raise ImportProblem(t("share.too_big", size=size // 1024, limit=MAX_FILE // 1024))
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        raise ImportProblem(t("share.damaged"))
    with archive:
        parts = {}
        for info in archive.infolist():
            name = info.filename
            if "/" in name or "\\" in name or ".." in name or name not in ALLOWED:
                raise ImportProblem(t("share.extra_file", name=name))
            if info.flag_bits & 0x1:
                raise ImportProblem(t("share.encrypted"))
            if info.file_size > MAX_PART:
                raise ImportProblem(t("share.part_too_big", name=name))
            try:
                with archive.open(info) as part:
                    raw = part.read(MAX_PART + 1)
            except (zipfile.BadZipFile, OSError, RuntimeError, ValueError):
                raise ImportProblem(t("share.damaged"))
            if len(raw) > MAX_PART:
                raise ImportProblem(t("share.part_too_big", name=name))
            try:
                parts[name] = json.loads(raw.decode("utf-8-sig"))
            except (UnicodeDecodeError, ValueError):
                raise ImportProblem(t("share.part_not_json", name=name))
    marks = {MARK: FORMAT, **OLD_MARKS}
    if not any(isinstance(parts.get(name), dict) and parts[name].get("format") == value
               for name, value in marks.items()):
        raise ImportProblem(t("share.no_format"))
    if "profile.json" not in parts:
        raise ImportProblem(t("share.no_profile"))

    profile = clean_profile(parts["profile.json"])
    if check_patterns:
        for where, settings in ((t("share.where_screen"), profile["source"].get("screen", {})),
                                (t("share.where_log"), profile["source"].get("log", {}))):
            if "line_pattern" in settings:
                reason = regex_check.check(settings["line_pattern"])
                if reason:
                    raise ImportProblem(t("share.bad_pattern", where=where, reason=reason))
    items = clean_phrases(parts.get("phrases.json", []))
    words = clean_slang(parts.get("slang.json", {}))
    summary = {
        "name": profile["name"],
        "source": t("share.source_" + profile["source"]["type"]),
        "process": profile.get("process", ""),
        "phrases": count_phrases(items),
        "slang": len(words),
    }
    return {"profile": profile, "phrases": items, "slang": words, "summary": summary}


def text(value, limit, what):
    """what — ключ названия поля в lang/ui_*.json (для понятной причины)."""
    if not isinstance(value, str):
        raise ImportProblem(t("share.need_text", what=t(what)))
    if len(value) > limit:
        raise ImportProblem(t("share.too_long", what=t(what), n=limit))
    if any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise ImportProblem(t("share.bad_chars", what=t(what)))
    return value


def number(value, low, high, default):
    """Число в пределах low..high. Не число, NaN или бесконечность -> default."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return default
    return min(max(value, low), high)


def text_list(value, count, limit, what):
    if not isinstance(value, list) or len(value) > count:
        raise ImportProblem(t("share.need_list", what=t(what), n=count))
    return [text(item, limit, what) for item in value]


def box(value):
    """[л, в, п, н] — четыре конечных числа от 0 до 1 (доли экрана), лево < право, верх < низ."""
    if not (isinstance(value, list) and len(value) == 4
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                    for v in value)):
        return False
    left, top, right, bottom = value
    return 0 <= left < right <= 1 and 0 <= top < bottom <= 1


def clean_profile(raw):
    if not isinstance(raw, dict):
        raise ImportProblem(t("share.need_object"))
    name = text(raw.get("name", ""), 60, "share.f_game").strip()
    if not name:
        raise ImportProblem(t("share.no_name"))
    result = {"name": name}

    process = raw.get("process", "")
    if isinstance(process, str) and re.fullmatch(r"[\w .()\-]{1,64}\.exe", process, re.IGNORECASE):
        result["process"] = process
    else:
        result["process"] = ""

    source = raw.get("source")
    if not isinstance(source, dict) or source.get("type") not in SOURCE_TYPES:
        raise ImportProblem(t("share.unknown_source"))
    result["source"] = clean_source(source)

    for key in ("my_language", "default_reply_language"):
        value = raw.get(key)
        if isinstance(value, str) and re.fullmatch(r"[a-z]{2}(-[A-Za-z]{2,4})?", value):
            result[key] = value
    if isinstance(raw.get("translator"), str) and re.fullmatch(r"[a-z_]{1,20}", raw["translator"]):
        result["translator"] = raw["translator"]
    result["max_messages"] = int(number(raw.get("max_messages"), 5, 200, 30))
    result["font_size"] = int(number(raw.get("font_size"), 8, 32, 12))

    keys = raw.get("hotkeys")
    if isinstance(keys, dict):
        import hotkeys
        result["hotkeys"] = {}
        for key, value in keys.items():
            if key in HOTKEY_NAMES and isinstance(value, str) and len(value) <= 30:
                try:
                    hotkeys.parse(value)
                    result["hotkeys"][key] = value
                except ValueError:
                    pass

    protect = raw.get("protect")
    if isinstance(protect, dict):
        clean = {}
        for key in ("enabled", "grid", "numbers"):
            if isinstance(protect.get(key), bool):
                clean[key] = protect[key]
        if "points" in protect:
            clean["points"] = text_list(protect["points"], 30, 10, "share.f_points")
        if "vehicles" in protect:
            clean["vehicles"] = text_list(protect["vehicles"], 3000, 60, "share.f_vehicles")
        result["protect"] = clean

    if "anticheat_warning" in raw:
        result["anticheat_warning"] = text(raw["anticheat_warning"], 2000, "share.f_warning")
    if "overlay_warning" in raw:
        result["overlay_warning"] = text(raw["overlay_warning"], 2000, "share.f_overlay_warning")
    return result


def clean_source(source):
    result = {"type": source["type"]}
    url = source.get("url", DEFAULT_URL)
    # Чужой профиль не может заставить программу ходить на другой сайт.
    port = re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):(\d{1,5})/?", url) if isinstance(url, str) else None
    if port and 1 <= int(port.group(1)) <= 65535:
        result["url"] = url
    else:
        result["url"] = DEFAULT_URL
    result["poll_seconds"] = number(source.get("poll_seconds"), 0.2, 10, 1.0)
    if isinstance(source.get("save_raw"), bool):
        result["save_raw"] = source["save_raw"]

    screen = source.get("screen")
    if isinstance(screen, dict):
        import source_screen
        clean = {}
        for key, default in source_screen.DEFAULTS.items():
            if key not in screen:
                continue
            value = screen[key]
            if key == "regions":
                if not isinstance(value, list) or len(value) > 20:
                    raise ImportProblem(t("share.need_list", what=t("share.f_regions"), n=20))
                clean[key] = [{"name": text(r.get("name", ""), 40, "share.f_region_name"), "box": r["box"]}
                              for r in value if isinstance(r, dict) and box(r.get("box"))]
            elif key == "anchor_areas":
                if not isinstance(value, list) or len(value) > 10 or not all(box(v) for v in value):
                    raise ImportProblem(t("share.bad_anchor_areas"))
                clean[key] = value
            elif key == "system_phrases":
                clean[key] = text_list(value, 200, 100, "share.f_system")
            elif key == "ocr_lang":
                if value in source_screen.OCR_LANGS:
                    clean[key] = value
            elif key == "read_mode":
                if value in ("always", "hotkey"):
                    clean[key] = value
            elif isinstance(default, bool):
                if isinstance(value, bool):
                    clean[key] = value
            elif isinstance(default, (int, float)):
                clean[key] = number(value, 0, 100, default)
            elif isinstance(default, str):
                clean[key] = text(value, regex_check.MAX_LENGTH, "share.f_screen_setting")
        if "threads" in clean:
            clean["threads"] = int(min(max(clean["threads"], 1), 16))
        result["screen"] = clean

    log = source.get("log")
    if isinstance(log, dict):
        clean = {"path": ""}                     # путь чужого компьютера не берём
        if log.get("encoding") in LOG_ENCODINGS:
            clean["encoding"] = log["encoding"]
        if "line_pattern" in log:
            clean["line_pattern"] = text(log["line_pattern"], regex_check.MAX_LENGTH, "share.f_pattern")
        if "system_phrases" in log:
            clean["system_phrases"] = text_list(log["system_phrases"], 200, 100, "share.f_system")
        result["log"] = clean
    return result


def clean_phrases(items, depth=0, counter=None):
    """Фразы: [{"text": ...}, {"folder": ..., "items": [...]}]."""
    counter = counter if counter is not None else [0]
    if not isinstance(items, list):
        raise ImportProblem(t("share.phrases_need_list"))
    result = []
    for item in items:
        counter[0] += 1
        if counter[0] > 2000:
            raise ImportProblem(t("share.too_many_phrases", n=2000))
        if not isinstance(item, dict):
            raise ImportProblem(t("share.phrases_damaged"))
        if "folder" in item:
            if depth >= 3:
                raise ImportProblem(t("share.too_deep"))
            result.append({"folder": text(item["folder"], 60, "share.f_folder"),
                           "items": clean_phrases(item.get("items", []), depth + 1, counter)})
        elif "text" in item:
            result.append({"text": text(item["text"], 300, "share.f_phrase")})
        else:
            raise ImportProblem(t("share.phrases_damaged"))
    return result


def count_phrases(items):
    return sum(count_phrases(i["items"]) if "folder" in i else 1 for i in items)


def clean_slang(words):
    if not isinstance(words, dict) or len(words) > 5000:
        raise ImportProblem(t("share.slang_damaged", n=5000))
    return {text(k, 60, "share.f_abbr"): text(v, 300, "share.f_meaning") for k, v in words.items()}


# ---------- импорт: запись ----------

def file_stem(name, folder):
    """Имя файла профиля из названия игры: только латиница, цифры и _. Не занятое."""
    stem = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40] or "game"
    candidate, number_ = stem, 2
    while any(os.path.exists(os.path.join(folder, candidate + suffix))
              for suffix in (".json", "_phrases.json", "_slang.json")):
        candidate = f"{stem}_{number_}"
        number_ += 1
    return candidate


def free_name(name, existing):
    """«Игра» -> «Игра (2)», если такое название уже есть."""
    if name not in existing:
        return name
    number_ = 2
    while f"{name} ({number_})" in existing:
        number_ += 1
    return f"{name} ({number_})"


def write_json(path, value):
    with open(path, "w", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=4)


def install(package, mode, folder=None):
    """Записывает проверенный профиль в папку профилей.
    mode: "new" — новая игра (при совпадении названия — «Название (2)»);
          "replace" — заменить игру с тем же названием (сначала копия в %APPDATA%/<APP_NAME>/backup_profiles).
    Возвращает название игры."""
    folder = folder or paths.PROFILES
    existing = paths.games(folder)
    profile = dict(package["profile"])
    name = profile["name"]

    if mode == "replace" and name in existing:
        old_file = existing[name]
        stem = os.path.splitext(old_file)[0]
        old_path = os.path.join(folder, old_file)
        with open(old_path, encoding="utf-8") as file:
            old = json.load(file)
        phrases_file = os.path.basename(old.get("phrases_file", stem + "_phrases.json"))
        slang_file = os.path.basename(old.get("slang_file", stem + "_slang.json"))
        # Копия старого профиля, фраз и сленга.
        backup = os.path.join(paths.DATA, "backup_profiles",
                              datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + "_" + stem)
        os.makedirs(backup, exist_ok=True)
        for part in (old_file, phrases_file, slang_file):
            if os.path.exists(os.path.join(folder, part)):
                shutil.copy2(os.path.join(folder, part), os.path.join(backup, part))
        # Личное игрока (ник, подсветка, окна…) остаётся.
        for key in PERSONAL:
            if key in old:
                profile[key] = old[key]
        if isinstance(old.get("source", {}).get("log"), dict) and "log" in profile["source"]:
            profile["source"]["log"]["path"] = old["source"]["log"].get("path", "")
        target = old_path
    else:
        profile["name"] = free_name(name, existing)
        stem = file_stem(profile["name"], folder)
        phrases_file, slang_file = stem + "_phrases.json", stem + "_slang.json"
        target = os.path.join(folder, stem + ".json")

    profile["phrases_file"] = phrases_file
    profile["slang_file"] = slang_file
    write_json(os.path.join(folder, phrases_file), package["phrases"])
    write_json(os.path.join(folder, slang_file), package["slang"])
    write_json(target, profile)
    return profile["name"]
