# Сравнение OCR-движков на ваших скриншотах (этап 5).
#
# Берёт все картинки из папки со скриншотами (по умолчанию tests\data\screens) и для каждой:
#   - вырезает область чата (CHAT_REGION ниже) и распознаёт её;
#   - распознаёт весь экран целиком (чтобы видеть разницу в скорости).
# Каждый движок меряется дважды:
#   «первый запуск» — загрузка модели плюс первое распознавание;
#   «повторно»      — среднее время следующих распознаваний (это и важно в игре).
# Для движков на Python ещё меряется процессорное время: если оно больше
# обычного времени, движок занимает несколько ядер процессора.
#
# Если рядом со скриншотом лежит .txt с тем же именем (набранный вручную
# текст чата), считается процент совпадения.
#
# Итог печатается здесь и сохраняется в results\сравнение_ocr_<дата>.html.
#
# Запуск:  python compare_ocr.py            (скриншоты из ..\screens)
#          python compare_ocr.py папка       (скриншоты из другой папки)

import base64
import difflib
import glob
import html
import io
import os
import sys
import time
import webbrowser

from PIL import Image

import ocr_engines
import paths

HERE = os.path.dirname(os.path.abspath(__file__))
SCREENS = os.path.join(HERE, "tests", "data", "screens")

# Где чат на экране, в долях от ширины и высоты: (лево, верх, право, низ).
# Сейчас это правый нижний угол Helldivers 2 над кнопкой «Открыть чат».
CHAT_REGION = (0.78, 0.55, 1.0, 0.93)

REPEATS = 3   # сколько раз повторять распознавание для замера «повторно»


def load_screens(folder):
    """Список (имя, весь экран, область чата, ожидаемый текст или None)."""
    screens = []
    for path in sorted(glob.glob(os.path.join(folder, "*.png")) + glob.glob(os.path.join(folder, "*.jpg"))):
        full = Image.open(path).convert("RGB")
        width, height = full.size
        left, top, right, bottom = CHAT_REGION
        chat = full.crop((int(width * left), int(height * top), int(width * right), int(height * bottom)))
        expected_path = os.path.splitext(path)[0] + ".txt"
        expected = None
        if os.path.exists(expected_path):
            with open(expected_path, encoding="utf-8") as file:
                expected = file.read()
        screens.append((os.path.basename(path), full, chat, expected))
    return screens


def similarity(text, expected):
    """Процент совпадения распознанного текста с набранным вручную."""
    if expected is None:
        return None
    clean = lambda t: " ".join(t.lower().split())
    return round(difflib.SequenceMatcher(None, clean(text), clean(expected)).ratio() * 100)


def measure_python(engine, screens):
    """Замеры для RapidOCR и EasyOCR. Возвращает словарь с результатами."""
    start = time.perf_counter()
    engine.load()
    engine.read(screens[0][2])
    first_ms = (time.perf_counter() - start) * 1000

    result = {"first_ms": first_ms, "chat": [], "full": []}
    for name, full, chat, expected in screens:
        for kind, image in (("chat", chat), ("full", full)):
            times, cpu_times, lines = [], [], []
            for _ in range(REPEATS):
                wall, cpu = time.perf_counter(), time.process_time()
                lines = engine.read(image)
                times.append((time.perf_counter() - wall) * 1000)
                cpu_times.append((time.process_time() - cpu) * 1000)
            result[kind].append({"lines": lines, "ms": sum(times) / len(times),
                                 "cpu_ms": sum(cpu_times) / len(cpu_times)})
    return result


def measure_windows(engine, screens):
    """Замеры для Windows OCR: все картинки одним вызовом PowerShell."""
    images = [chat for _, _, chat, _ in screens] + [full for _, full, _, _ in screens]
    answers = engine.read_many(images, REPEATS + 1)
    count = len(screens)
    result = {"first_ms": answers[0][1][0] if answers[0][1] else 0, "chat": [], "full": []}
    for index, (lines, times, error) in enumerate(answers):
        repeat = times[1:] or times
        item = {"lines": lines if not error else ["ОШИБКА: " + error],
                "ms": sum(repeat) / len(repeat) if repeat else 0, "cpu_ms": None}
        result["chat" if index < count else "full"].append(item)
    return result


def main(folder=None, out=print):
    """folder: папка со скриншотами. out: куда писать ход проверки (по умолчанию в терминал).
    Возвращает путь к таблице или None."""
    folder = folder or (sys.argv[1] if len(sys.argv) > 1 else SCREENS)
    screens = load_screens(folder)
    if not screens:
        out("В папке", os.path.abspath(folder), "нет скриншотов (.png или .jpg).")
        return None
    out(f"Скриншотов: {len(screens)}. Область чата: {CHAT_REGION}\n")

    engines = ocr_engines.all_engines()
    results = []   # (движок, замеры или текст ошибки)
    for engine in engines["python"] + engines["windows"]:
        out("Проверяю", engine.name, "…")
        try:
            if isinstance(engine, ocr_engines.WindowsOcrBatch):
                data = measure_windows(engine, screens)
            else:
                data = measure_python(engine, screens)
        except Exception as error:
            out("   не работает:", error)
            results.append((engine, str(error)))
            continue
        chat_ms = sum(i["ms"] for i in data["chat"]) / len(data["chat"])
        full_ms = sum(i["ms"] for i in data["full"]) / len(data["full"])
        out(f"   первый запуск {data['first_ms']:.0f} мс, область чата {chat_ms:.0f} мс, "
              f"весь экран {full_ms:.0f} мс ({engine.device})")
        for (name, _, _, expected), item in zip(screens, data["chat"]):
            score = similarity("\n".join(item["lines"]), expected)
            extra = f"  [{score}%]" if score is not None else ""
            out(f"      {name}: {' | '.join(item['lines'])}{extra}")
        results.append((engine, data))

    path = save_html(screens, results)
    out("\nТаблица сохранена:", path)
    webbrowser.open("file:///" + path.replace("\\", "/"))
    return path


def thumbnail(image, width=420):
    """Картинка прямо внутри HTML, уменьшенная."""
    image = image.copy()
    image.thumbnail((width, width * 2))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def save_html(screens, results):
    e = html.escape
    folder = paths.RESULTS
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "сравнение_ocr_" + time.strftime("%Y-%m-%d_%H-%M") + ".html")

    def average(items, key):
        values = [i[key] for i in items if i[key] is not None]
        return f"{sum(values) / len(values):.0f}" if values else "—"

    summary = ""
    for engine, data in results:
        if isinstance(data, str):
            summary += f"<tr><td>{e(engine.name)}</td><td colspan='6' class='err'>не работает: {e(data)}</td></tr>"
            continue
        scores = [similarity("\n".join(i["lines"]), s[3]) for i, s in zip(data["chat"], screens)]
        scores = [s for s in scores if s is not None]
        summary += (f"<tr><td>{e(engine.name)}</td><td>{e(engine.device)}</td>"
                    f"<td>{data['first_ms']:.0f}</td>"
                    f"<td>{average(data['chat'], 'ms')}</td><td>{average(data['chat'], 'cpu_ms')}</td>"
                    f"<td>{average(data['full'], 'ms')}</td>"
                    f"<td>{(str(round(sum(scores) / len(scores))) + '%') if scores else '—'}</td></tr>")

    sections = ""
    for index, (name, full, chat, expected) in enumerate(screens):
        rows = ""
        for engine, data in results:
            if isinstance(data, str):
                continue
            chat_item, full_item = data["chat"][index], data["full"][index]
            score = similarity("\n".join(chat_item["lines"]), expected)
            rows += (f"<tr><td>{e(engine.name)}</td>"
                     f"<td><pre>{e(chr(10).join(chat_item['lines']))}</pre>"
                     f"<div class='ms'>{chat_item['ms']:.0f} мс"
                     f"{' · совпадение ' + str(score) + '%' if score is not None else ''}</div></td>"
                     f"<td><pre>{e(chr(10).join(full_item['lines']))}</pre>"
                     f"<div class='ms'>{full_item['ms']:.0f} мс</div></td></tr>")
        expected_html = f"<p><b>Ожидалось:</b></p><pre>{e(expected)}</pre>" if expected else ""
        sections += (f"<h3>{e(name)}</h3><p><img src='{thumbnail(chat)}'></p>{expected_html}"
                     f"<table><tr><th>Движок</th><th>Область чата</th><th>Весь экран</th></tr>{rows}</table>")

    page = f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">
<title>Сравнение OCR</title><style>
body {{ font-family: Segoe UI, sans-serif; margin: 20px; }}
table {{ border-collapse: collapse; margin-bottom: 20px; }}
td, th {{ border: 1px solid #ccc; padding: 6px 8px; vertical-align: top; }}
th {{ background: #f0f0f0; }} .ms {{ color: #888; font-size: 12px; }} .err {{ color: #c0392b; }}
pre {{ margin: 0; font-family: Segoe UI, sans-serif; white-space: pre-wrap; max-width: 520px;
       max-height: 260px; overflow: auto; }}
img {{ border: 1px solid #ccc; }}
</style></head><body>
<h2>Сравнение OCR-движков · {time.strftime("%d.%m.%Y %H:%M")}</h2>
<p>Скриншотов: {len(screens)}. Область чата (доли экрана): {CHAT_REGION}. Повторов на замер: {REPEATS}.</p>
<table><tr><th>Движок</th><th>Где работает</th><th>Первый запуск, мс</th>
<th>Область чата, мс</th><th>Процессорное время на область, мс</th><th>Весь экран, мс</th><th>Совпадение</th></tr>
{summary}</table>
<p class="ms">«Первый запуск» включает загрузку модели. «Процессорное время» больше обычного,
если движок занимает несколько ядер. У Windows OCR оно не меряется: он работает в отдельном процессе.</p>
{sections}
</body></html>"""
    with open(path, "w", encoding="utf-8") as file:
        file.write(page)
    return path


if __name__ == "__main__":
    main()
