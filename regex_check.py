# Проверка шаблона строки (регулярного выражения) перед тем, как им пользоваться.
#
# Шаблон пишет игрок («Настройки → Источник чата…») или он приходит в чужом
# профиле игры (импорт). Плохой шаблон может «зависнуть»: например (a+)+$ на
# строке из 30 букв «a» разбирается минуты, и всё это время чтение чата стоит.
# Python не умеет прервать такой разбор, поэтому пробный разбор идёт в отдельном
# процессе: если он не уложился в отведённое время, процесс закрываем, а шаблон
# не принимаем.

import multiprocessing
import re
from ui import t

MAX_LENGTH = 500          # длиннее шаблон строки не бывает нужен
TIME_LIMIT = 2.0          # секунд на пробный разбор всех строк
START_LIMIT = 60.0        # сколько ждать запуска процесса проверки (медленный диск)


def trial_lines():
    """Строки для пробного разбора: обычный чат и «неудобные» длинные строки,
    на которых плохие шаблоны зависают."""
    lines = ["[12:34] Ivan: привет всем", "Bob_1: gg wp", "12:34", "", "Ник: " + "текст " * 40]
    for char in "aA1 :[]-_.,!?/@é\tя":
        lines.append(char * 32 + "\x00")           # экспонента: (a+)+$, (a|a)*b
        lines.append(char * 1000 + "\x00")         # степень: a*a*a*b
    lines.append("a:" * 500 + "\x00")
    lines.append("[12:34] " * 120 + "\x00")
    return lines


def _trial(pattern, connection):
    """Выполняется в отдельном процессе: разбирает все пробные строки."""
    connection.send("ready")
    compiled = re.compile(pattern)
    for line in trial_lines():
        compiled.match(line)
        compiled.search(line)
    connection.send("ok")
    connection.close()


def check(pattern, groups=("nick", "text"), time_limit=TIME_LIMIT):
    """Возвращает None, если шаблон годится, иначе понятную причину (строку)."""
    if not isinstance(pattern, str) or not pattern.strip():
        return t("pattern.empty")
    if len(pattern) > MAX_LENGTH:
        return t("pattern.too_long", n=MAX_LENGTH)
    try:
        compiled = re.compile(pattern)
    except re.error as error:
        return t("pattern.error", error=error)
    missing = [name for name in groups if name not in compiled.groupindex]
    if missing:
        return t("pattern.groups", groups=", ".join(f"(?P<{name}>...)" for name in groups))
    return hang_reason(pattern, time_limit)


def hang_reason(pattern, time_limit=TIME_LIMIT):
    """Пробный разбор в отдельном процессе. None — уложился, иначе причина."""
    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(target=_trial, args=(pattern, child), daemon=True)
    try:
        process.start()
    except Exception as error:
        return t("pattern.check_failed", error=error)
    child.close()
    try:
        # Сначала ждём, пока процесс запустится (это не считается временем разбора).
        if not parent.poll(START_LIMIT):
            return t("pattern.check_failed", error=t("pattern.not_started"))
        parent.recv()
        if parent.poll(time_limit) and parent.recv() == "ok":
            return None
        if not process.is_alive():
            return t("pattern.check_failed", error=t("pattern.crashed"))
        return t("pattern.too_slow", n=f"{time_limit:g}")
    except (EOFError, OSError):
        return t("pattern.check_failed", error=t("pattern.crashed"))
    finally:
        if process.is_alive():
            process.terminate()
        process.join(2)
        parent.close()
