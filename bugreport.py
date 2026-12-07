# «Сообщить об ошибке»: собирает короткий отчёт для страницы Issues на GitHub.
#
# В отчёт попадает только:
#   - название и версия программы, какая сборка (полная, лёгкая, из исходников);
#   - версия Windows, язык интерфейса, игра и тип источника чата;
#   - строки журнала программы только с последнего запуска этой версии (не больше 60), очищенные:
#       строки чата («[14] ник: текст», «ник: текст») -> <строка чата убрана>,
#       ключи переводчиков -> ***, длинные «токены» -> ***,
#       всё в кавычках (тексты чата, ники, фразы) -> «…»,
#       имя пользователя Windows в путях -> <user>.
# Программа сама ничего не отправляет: игрок видит отчёт, программа кладёт его
# в буфер обмена и открывает страницу новой Issue, а вставляет и отправляет игрок.

import os
import platform
import re
import urllib.parse

import paths
from ui import t

LOG_LINES = 60          # сколько последних строк журнала брать
FLAVOR_NAMES = {"full": "full", "lite": "lite (no OCR)", "source": "from source"}

# Длинные строки из букв и цифр похожи на ключи и токены: прячем, даже если ключ не наш.
TOKEN = re.compile(r"\b(?=[A-Za-z0-9_\-:.]*\d)(?=[A-Za-z0-9_\-:.]*[A-Za-z])[A-Za-z0-9_\-:.]{24,}\b")
# Текст в кавычках: «…», "…", '…', “…”. Пути в строках File "…" обрабатываются отдельно.
QUOTED = [re.compile(r"«[^»]*»"), re.compile(r"“[^”]*”"), re.compile(r'"[^"\n]*"'),
          re.compile(r"'[^'\n]*'")]
# Строка трассировки Python: File "C:\...\main.py", line 12, in run — её путь оставляем.
TRACE = re.compile(r'^(\s*File )"([^"]+)"(.*)$')
# Слова после «key=», «Bearer», «api_key» — тоже прячем.
SECRET = re.compile(r"(?i)\b(api[_-]?key|key|token|authorization|password|bearer)(\s*[\"']?\s*[:=]\s*[\"']?|\s+)(\S+)")
# Строка чата: «[14] ник: текст», «[12:34] ник: текст», «[All] [12:34] ник: текст», «ник: текст»,
# «小龙：你好». Ник — одно «слово» без пробелов в начале строки, за двоеточием обычный текст.
CHAT = re.compile(r"^\s*(?:\[[^\]\n]*\]\s*)*(?P<nick>[^\s:：\[\]]+)(?::\s+|：\s*)\S")
CHAT_REMOVED = "<строка чата убрана>"
# Начала строк журнала, похожие на «ник: текст», но нужные для разбора ошибки.
LOG_PREFIXES = {"deepl", "openai", "google", "mymemory", "microsoft", "libretranslate", "libre", "ollama",
                "lmstudio", "ocr", "rapidocr", "onnxruntime", "http", "https", "url", "file"}
EXCEPTION = re.compile(r"(?i)^[\w.]*(error|exception|warning|exit|interrupt|failure)$|^traceback$")
# Строка начала работы программы в журнале: «=== 2026-12-07 14:00:00 запуск <APP_NAME> v1.0.0».
START = re.compile(r"^=== .*запуск \S+ (?P<version>\S+)\s*$")


def is_chat_line(line):
    """Похоже на строку чата (ник и текст игрока)? Имена ошибок Python и переводчиков — не чат."""
    found = CHAT.match(line)
    if not found:
        return False
    nick = found.group("nick")
    return nick.lower() not in LOG_PREFIXES and not EXCEPTION.match(nick)


def user_names():
    """Как может выглядеть имя пользователя Windows в путях."""
    names = set()
    for variable in ("USERNAME", "USER"):
        if os.environ.get(variable):
            names.add(os.environ[variable])
    home = os.path.expanduser("~")
    if home and os.path.basename(home):
        names.add(os.path.basename(home))
    return {name for name in names if len(name) >= 2}


def hide_user(text):
    """C:\\Users\\Ivan\\... -> C:\\Users\\<user>\\..."""
    for name in sorted(user_names(), key=len, reverse=True):
        text = re.sub(re.escape(name), "<user>", text, flags=re.IGNORECASE)
    return text


def all_keys():
    """Все сохранённые ключи переводчиков (чтобы точно не попали в отчёт)."""
    try:
        import keystore
        import translators
        return [keystore.get(name) for name in translators.ENGINES]
    except Exception:
        return []


def clean_line(line, keys):
    """Одна строка журнала без ключей, текстов чата и имени пользователя."""
    for key in keys:
        if key and len(key) >= 4:
            line = line.replace(key, "***")
    found = TRACE.match(line)
    if found:
        # Путь к файлу программы нужен для разбора ошибки; имя пользователя из него убираем.
        return hide_user(f'{found.group(1)}"{found.group(2)}"{clean_text(found.group(3))}')
    if is_chat_line(line):
        return CHAT_REMOVED                     # ник и текст игрока целиком, с кавычками или без
    return hide_user(clean_text(line))


def clean_text(text):
    # «Authorization: <схема> <ключ>» (Bearer, DeepL-Auth-Key, Basic…) — всё значение до конца строки.
    text = re.sub(r"(?i)\b(authorization\s*[\"']?\s*[:=]\s*)[^\n]*", r"\1***", text)
    text = re.sub(r"(?i)\bbearer\s+\S+", "Bearer ***", text)
    text = SECRET.sub(lambda m: m.group(1) + m.group(2) + "***", text)
    text = TOKEN.sub("***", text)
    for pattern in QUOTED:
        text = pattern.sub(lambda m: m.group(0)[0] + "…" + m.group(0)[-1], text)
    return text


def last_log_lines(path=None, count=LOG_LINES, version=None):
    """Строки журнала с последнего запуска этой версии (не больше count).
    Если такого запуска в журнале нет — просто последние count строк."""
    path = path or os.path.join(paths.LOGS, paths.LOG_NAME)
    version = version or paths.VERSION
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            lines = file.read().splitlines()
    except OSError:
        return []
    for index in range(len(lines) - 1, -1, -1):
        found = START.match(lines[index])
        if found and found.group("version") == version:
            lines = lines[index:]
            break
    return lines[-count:]


def build(game="", source_type="", log_path=None, keys=None):
    """Текст отчёта (Markdown для GitHub)."""
    import ui
    keys = all_keys() if keys is None else keys
    lines = [clean_line(line, keys) for line in last_log_lines(log_path)]
    windows = f"{platform.system()} {platform.release()} ({platform.version()})"
    parts = [
        "### What happened / Что случилось",
        "",
        "<!-- " + t("report.describe") + " -->",
        "",
        "### Environment",
        "",
        f"- {paths.APP_NAME} {paths.VERSION}, build: {FLAVOR_NAMES.get(paths.flavor(), paths.flavor())}",
        f"- {windows}",
        f"- UI language: {ui.language()}",
        f"- Game: {game or '-'}, chat source: {source_type or '-'}",
        "",
        "### Last log lines (keys, chat text and user name removed)",
        "",
        "```",
        *(lines or ["(empty)"]),
        "```",
    ]
    return "\n".join(parts)


def issue_url():
    """Страница новой Issue. В адресе только заголовок с версией, без личных данных."""
    title = f"Bug report: {paths.APP_NAME} {paths.VERSION}"
    return f"https://github.com/{paths.REPO}/issues/new?" + urllib.parse.urlencode({"title": title})


def show(root, report):
    """Окно с отчётом: игрок видит, что уйдёт, и сам решает — скопировать и открыть GitHub."""
    import tkinter as tk
    import webbrowser

    import theme
    import titlebar
    top = tk.Toplevel(root)
    top.title(t("report.title"))
    top.geometry(theme.size(top, 760, 520))
    content = titlebar.decorate(top).body
    tk.Label(content, text=t("report.intro"), justify="left", anchor="w", wraplength=720).pack(
        fill="x", padx=12, pady=(12, 6))
    text = tk.Text(content, wrap="none", relief="flat", padx=8, pady=6, height=16)
    text.insert("1.0", report)
    text.config(state="disabled")
    text.pack(fill="both", expand=True, padx=12)
    status = tk.Label(content, text="", fg=theme.MUTED, anchor="w", justify="left", wraplength=720)
    status.pack(fill="x", padx=12, pady=(6, 0))
    buttons = tk.Frame(content)
    buttons.pack(fill="x", padx=12, pady=12)

    def copy_and_open():
        top.clipboard_clear()
        top.clipboard_append(report)
        top.update()
        webbrowser.open(issue_url())
        status.config(text=t("report.copied"))

    tk.Button(buttons, text=t("common.cancel"), command=top.destroy).pack(side="right")
    tk.Button(buttons, text=t("report.copy_open"), command=copy_and_open).pack(side="right", padx=(0, 6))
    return top
