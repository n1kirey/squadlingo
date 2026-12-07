"""Чтение с экрана: повторы, эталонные кадры OCR и свои скриншоты"""

import difflib
import glob
import json
import os

import paths
import source_screen
from helpers import SCREENS, USER_SCREENS, Skip, equal


def messages(*pairs):
    return [{"nick": n, "text": t, "enemy": False, "mode": ""} for n, t in pairs]


def test_repeat_shown():
    """Второе «help» от того же игрока показывается"""
    source = source_screen.ScreenSource({"screen": {}})
    first = source.new_messages([messages(("Ivan", "help"))], 0)
    second = source.new_messages([messages(("Ivan", "help"), ("Ivan", "help"))], 1)
    equal(len(first), 1, "новых в первом кадре")
    equal(len(second), 1, "новых во втором кадре")


def test_same_screen_no_duplicates():
    """Тот же экран ещё раз — ничего нового"""
    source = source_screen.ScreenSource({"screen": {}})
    source.new_messages([messages(("Ivan", "help"), ("Bob", "ok"))], 0)
    equal(source.new_messages([messages(("Ivan", "help"), ("Bob", "ok"))], 1), [], "новые")


def test_flicker_no_duplicate():
    """Строку на миг не распознали, потом снова видна — повтора нет"""
    source = source_screen.ScreenSource({"screen": {}})
    source.new_messages([messages(("Ivan", "help"), ("Bob", "ok"))], 0)
    source.new_messages([messages(("Bob", "ok"))], 1)
    equal(source.new_messages([messages(("Ivan", "help"), ("Bob", "ok"))], 2), [], "новые")


def test_ocr_typo_same_line():
    """OCR прочитал строку чуть иначе («he1p») — это та же строка"""
    source = source_screen.ScreenSource({"screen": {}})
    source.new_messages([messages(("Ivan", "need help on B"))], 0)
    equal(source.new_messages([messages(("Ivan", "need he1p on B"))], 1), [], "новые")


def test_user_screenshots():
    """Свои скриншоты игры (папка в переменной <APP_NAME>_SCREENS): RapidOCR находит чат и ник"""
    if not USER_SCREENS:
        raise Skip("своих скриншотов нет (папка задаётся переменной " + paths.env("SCREENS") + ")")
    files = sorted(glob.glob(os.path.join(USER_SCREENS, "*.png")) + glob.glob(os.path.join(USER_SCREENS, "*.jpg")))
    if not files:
        raise Skip("нет скриншотов в папке " + paths.env("SCREENS") + "")
    need_rapidocr()
    from PIL import Image
    found = []
    for path in files:
        image = Image.open(path).convert("RGB")
        # Область чата Helldivers 2 (справа внизу), как в сравнении OCR.
        region = {"name": "chat", "box": [0.78, 0.55, 1.0, 0.93]}
        source = source_screen.ScreenSource({"screen": {"use_anchor": False, "regions": [region]}},
                                            grab=lambda image=image: image)
        for _ in range(2):
            found += source.poll()             # один снимок сразу, без фонового потока
        assert source.engine is not None, source.describe()
    assert found, f"ни одного сообщения на {len(files)} скриншотах"
    print(f"                найдено сообщений: {len(found)}")


# ---------- эталонные кадры (синтетические, ники выдуманные) ----------

def need_rapidocr():
    try:
        import rapidocr  # noqa: F401
    except ImportError:
        raise Skip("не установлен rapidocr")


def reference():
    with open(os.path.join(SCREENS, "expected.json"), encoding="utf-8") as file:
        return json.load(file)


def similar(a, b):
    """Похожесть строк 0..1 (OCR иногда путает похожие буквы: B и В)."""
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()


def read_frame(file, info, use_anchor):
    from PIL import Image
    image = Image.open(os.path.join(SCREENS, file)).convert("RGB")
    settings = {"ocr_lang": info["ocr_lang"], "use_anchor": use_anchor,
                "regions": [] if use_anchor else [{"name": "chat", "box": [0.6, 0.55, 1.0, 0.86]}]}
    source = source_screen.ScreenSource({"screen": settings}, grab=lambda: image)
    found = []
    for _ in range(3):
        found += source.poll()
    assert source.engine is not None, source.describe()
    return found


def test_reference_frames_present():
    """Эталонные кадры на месте: 4 кадра (ru+en, en, zh, ja), у каждого ожидаемые сообщения"""
    expected = reference()
    equal(sorted(expected), ["chat_en.png", "chat_ja.png", "chat_ru_en.png", "chat_zh.png"], "кадры")
    for file, info in expected.items():
        assert os.path.exists(os.path.join(SCREENS, file)), f"нет {file}"
        assert info["messages"], f"{file}: нет ожидаемых сообщений"


def test_reference_frames_ocr():
    """Эталонные кадры: каждый ник и текст распознаны (похожесть не ниже 85%) — долго"""
    need_rapidocr()
    for file, info in reference().items():
        found = read_frame(file, info, use_anchor=False)
        for wanted in info["messages"]:
            best = max(found, key=lambda m: similar(m["nick"], wanted["nick"]) + similar(m["text"], wanted["text"]),
                       default=None)
            assert best, f"{file}: ничего не распознано"
            assert similar(best["nick"], wanted["nick"]) >= 0.85, f"{file}: ник {wanted['nick']!r} -> {best['nick']!r}"
            assert similar(best["text"], wanted["text"]) >= 0.85, f"{file}: текст {wanted['text']!r} -> {best['text']!r}"


def test_reference_frames_anchor():
    """Эталонные кадры (кириллица): чат найден над надписью «ОТКРЫТЬ ЧАТ», ники не обрезаны"""
    need_rapidocr()
    for file, info in reference().items():
        if info["ocr_lang"] != "cyrillic":
            continue                       # надпись русская: её читает только русская модель
        found = read_frame(file, info, use_anchor=True)
        nicks = {m["nick"] for m in found}
        for wanted in info["messages"]:
            assert any(similar(nick, wanted["nick"]) >= 0.85 for nick in nicks),                 f"{file}: ник {wanted['nick']!r} не найден над надписью, найдены {sorted(nicks)}"
