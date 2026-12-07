# Защита игровых меток от перевода.
#
# Перед переводом метки заменяются на [1], [2]..., после перевода возвращаются.
# Иначе переводчик делает из «jedziemy na B, czołg w D5» «Едем в Б, танк в Д5».
#
# Что защищаем (настройки в профиле игры, раздел "protect"):
#   "grid":     квадраты карты вроде D5, A10 (буква A–L и число 1–12, отдельным словом);
#   "points":   точки захвата — одиночные заглавные буквы (A, B, C...) только отдельным
#               словом: «B» защищается, а буква внутри слова «Bob» — нет;
#   "numbers":  отдельные числа (100, 2.5);
#   "vehicles": названия техники — только из списка в профиле (программа сама их не придумывает).
# Кроме того, "names" (не из профиля, а из словаря сленга, см. slang.names): сокращение -> название,
# например dc -> Discord. Сокращение прячется в метку, а после перевода на его место встаёт название:
# «add me on dc» -> «add me on [1]» -> «добавь меня в [1]» -> «добавь меня в Discord»
# (иначе переводчик делает из dc «округ Колумбия» или «постоянный ток»).

import re

DEFAULTS = {
    "enabled": True,
    "grid": True,
    "points": ["A", "B", "C", "D", "E"],
    "numbers": True,
    "vehicles": [],
}

PLACEHOLDER = re.compile(r"\[(\d+)\]")
# «A» в начале фразы (начало текста или после . ! ?), за которой идёт слово
# со строчной буквы, — артикль, а не точка.
# Исключение: «A and B», «A or C», «A is capped» — это точки.
ARTICLE = r"(?!(?:(?<=^A)|(?<=[.!?]\sA))\s+(?!(?:and|or|is|to|was|then)\b)[a-zà-ÿ])"


def settings_with_defaults(settings):
    result = dict(DEFAULTS)
    result.update(settings or {})
    return result


def patterns(settings):
    """Регулярные выражения по порядку: сначала длинные метки, потом короткие."""
    found = []
    vehicles = sorted((v for v in settings["vehicles"] if v.strip()), key=len, reverse=True)
    if vehicles:
        names = "|".join(re.escape(v.strip()) for v in vehicles)
        found.append(re.compile(r"(?<![\w-])(?:" + names + r")(?![\w-])", re.IGNORECASE))
    if settings["grid"]:
        found.append(re.compile(r"(?<![\w-])[A-La-l](?:1[0-2]|[1-9])(?![\w-])"))
    points = [p for p in settings["points"] if p.strip()]
    if points:
        # Только заглавные и только отдельным словом.
        # «A» перед словом со строчной буквы — английский артикль («A tank at B»),
        # а не точка. «go A», «A!», «A и B» — точка.
        names = "|".join(re.escape(p.strip()) + (ARTICLE if p.strip() == "A" else "")
                         for p in points)
        found.append(re.compile(r"(?<![\w'-])(?:" + names + r")(?![\w'-])"))
    if settings["numbers"]:
        found.append(re.compile(r"(?<![\w.,-])\d+(?:[.,]\d+)?(?![\w-])"))
    return found


def hide(text, settings):
    """'go B, tank at D5' -> ('go [2], tank at [1]', {'1': 'D5', '2': 'B'}).
    Если в тексте уже есть что-то вроде [1], ничего не трогаем."""
    settings = settings_with_defaults(settings)
    if PLACEHOLDER.search(text):
        return text, {}
    saved = {}
    names = settings.get("names") or {}
    if names:
        lookup = {key.lower(): value for key, value in names.items()}
        pattern = re.compile(r"(?<![\w'-])(?:" + "|".join(re.escape(k) for k in sorted(lookup, key=len, reverse=True))
                             + r")(?![\w'-])", re.IGNORECASE)

        def replace_name(match):
            number = str(len(saved) + 1)
            saved[number] = lookup[match.group(0).lower()]
            return "[" + number + "]"
        text = pattern.sub(replace_name, text)
    if not settings["enabled"]:
        return text, saved

    for pattern in patterns(settings):
        def replace(match):
            number = str(len(saved) + 1)
            saved[number] = match.group(0)
            return "[" + number + "]"
        # Не трогаем уже поставленные метки.
        parts = re.split(r"(\[\d+\])", text)
        text = "".join(part if PLACEHOLDER.fullmatch(part) else pattern.sub(replace, part)
                       for part in parts)
    return text, saved


def restore(text, saved):
    """Возвращает метки на место. Если какая-то метка потерялась, возвращает None."""
    if not saved:
        return text
    if sorted(PLACEHOLDER.findall(text)) != sorted(saved):
        return None
    return PLACEHOLDER.sub(lambda match: saved.get(match.group(1), match.group(0)), text)
