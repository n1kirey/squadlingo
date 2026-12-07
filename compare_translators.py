# Сравнение переводчиков на тестовых сообщениях.
#
# Прогоняет каждое сообщение через все переводчики (Google, MyMemory и вашу
# локальную модель, если она подключена в профиле) и показывает таблицу:
# сколько миллисекунд занял перевод и что получилось.
# Таблица печатается здесь и сохраняется в results/сравнение_<дата>.html.
#
# Запуск:  python compare_translators.py
# Один прогон тратит около 800 символов дневного лимита MyMemory.

import html
import json
import os
import sys
import time
import webbrowser

import paths
import slang
from core import detect_by_letters

HERE = os.path.dirname(os.path.abspath(__file__))

# (язык, сообщение). Похожи на то, что пишут в чате War Thunder.
MESSAGES = [
    ("английский", "cap C please, we are losing"),
    ("английский", "enemy tank behind the church"),
    ("английский", "nice shot mate"),
    ("китайский", "小心右边有坦克"),
    ("китайский", "我们去B点"),
    ("китайский", "谢谢队友"),
    ("японский", "右側に敵がいます"),
    ("японский", "Bに行きます"),
    ("японский", "ありがとう！"),
    ("корейский", "좋은 게임이었어요"),
    ("корейский", "왼쪽에 적 전차"),
    ("корейский", "도와주세요"),
    ("немецкий", "Panzer links hinter dem Haus"),
    ("немецкий", "wir verlieren, alle zu B"),
    ("немецкий", "danke für die Hilfe"),
    ("польский", "uwaga, czołg za domem"),
    ("польский", "jedziemy na A"),
    ("польский", "dzięki, dobra robota"),
    ("турецкий", "iyi oyun arkadaşlar"),
    ("турецкий", "sağda düşman tankı var"),
    ("турецкий", "B noktasına gidin"),
    ("сленг", "gg wp"),
    ("сленг", "rtb pls"),
    ("сленг", "spaa on B, cas incoming"),
    ("сленг", "o7"),
    ("сленг", "uptier again, ez for reds"),
]


def load_profile():
    paths.prepare()
    path = paths.profile_path("War Thunder")
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def run_one(function, text, source):
    """Возвращает (миллисекунды, перевод или текст ошибки, ошибка_ли)."""
    start = time.perf_counter()
    try:
        result = function(text, source, "ru")
        ok, answer = True, result["text"]
    except Exception as error:
        ok, answer = False, "ОШИБКА: " + str(error)[:80]
    return round((time.perf_counter() - start) * 1000), answer, not ok


def main(out=print):
    """out: куда писать ход проверки (по умолчанию в терминал). Возвращает путь к таблице."""
    profile = load_profile()
    dictionary = slang.load(os.path.join(paths.PROFILES, profile.get("slang_file", "slang.json")))

    # Все включённые переводчики (Настройки → Переводчик…) плюс бесплатные Google и MyMemory.
    import translators as chain_module
    chain_module.configure(profile)
    chain_module.settings.slang = dictionary
    names = chain_module.chain() + [n for n in ("google", "mymemory") if n not in chain_module.chain()]
    translators = [(chain_module.ENGINES[name].title,
                    lambda t, s, g, name=name: chain_module.call(
                        name, t, s, g, timeout=60 if name == "openai" else 15))
                   for name in names]
    out("Переводчики: " + ", ".join(title for title, _ in translators) + "\n")

    rows = []
    for number, (language, text) in enumerate(MESSAGES, start=1):
        # Как в программе: иероглифы и кириллицу узнаём по буквам, латиницу — автоопределением.
        source = detect_by_letters(text) or "auto"
        results = [run_one(function, text, source) for name, function in translators]
        meaning = slang.whole(dictionary, text)
        notes = [meaning] if meaning else slang.explain(dictionary, text)
        rows.append((number, language, text, results, "; ".join(notes)))

        out(f"{number:2}. [{language}] {text}")
        for (name, _), (ms, answer, failed) in zip(translators, results):
            out(f"      {name:<22} {ms:>6} мс   {answer}")
        if notes:
            out(f"      {'Словарь сленга':<22} {'':>6}      {'; '.join(notes)}")

    # Итоги: среднее время и число ошибок у каждого переводчика.
    out("\nИтого:")
    totals = []
    for index, (name, _) in enumerate(translators):
        times = [row[3][index][0] for row in rows if not row[3][index][2]]
        errors = sum(1 for row in rows if row[3][index][2])
        average = round(sum(times) / len(times)) if times else 0
        totals.append((name, average, errors))
        out(f"   {name:<22} в среднем {average} мс, ошибок: {errors} из {len(rows)}")

    path = save_html(translators, rows, totals)
    out(f"\nТаблица сохранена: {path}")
    webbrowser.open("file:///" + path.replace("\\", "/"))
    return path


def save_html(translators, rows, totals):
    folder = paths.RESULTS
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "сравнение_" + time.strftime("%Y-%m-%d_%H-%M") + ".html")
    e = html.escape
    head = "".join(f"<th>{e(name)}</th>" for name, _ in translators)
    body = ""
    for number, language, text, results, notes in rows:
        cells = ""
        for ms, answer, failed in results:
            style = ' class="err"' if failed else ""
            cells += f"<td{style}>{e(answer)}<div class='ms'>{ms} мс</div></td>"
        body += (f"<tr><td>{number}</td><td>{e(language)}</td><td>{e(text)}</td>"
                 f"{cells}<td class='slang'>{e(notes)}</td></tr>")
    total_cells = "".join(f"<td><b>{average} мс</b> в среднем<br>ошибок: {errors}</td>"
                          for name, average, errors in totals)
    page = f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">
<title>Сравнение переводчиков</title><style>
body {{ font-family: Segoe UI, sans-serif; margin: 20px; }}
table {{ border-collapse: collapse; }} td, th {{ border: 1px solid #ccc; padding: 6px 8px; vertical-align: top; }}
th {{ background: #f0f0f0; }} .ms {{ color: #888; font-size: 12px; }} .err {{ color: #c0392b; }}
.slang {{ color: #555; font-size: 13px; }} tfoot td {{ background: #fafafa; }}
</style></head><body>
<h2>Сравнение переводчиков · {time.strftime("%d.%m.%Y %H:%M")}</h2>
<table><thead><tr><th>№</th><th>Язык</th><th>Сообщение</th>{head}<th>Словарь сленга</th></tr></thead>
<tbody>{body}</tbody>
<tfoot><tr><td colspan="3">Итого</td>{total_cells}<td></td></tr></tfoot></table>
</body></html>"""
    with open(path, "w", encoding="utf-8") as file:
        file.write(page)
    return path


if __name__ == "__main__":
    main()
