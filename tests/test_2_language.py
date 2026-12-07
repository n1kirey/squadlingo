"""Определение языка: украинский и русский, режимы чата"""

import core
import source_war_thunder
from helpers import equal


def check(text, expected):
    equal(core.detect_by_letters(text), expected, f"язык «{text}»")


def test_ukrainian_letters():
    """Буквы і, ї, є, ґ -> украинский"""
    check("Їдемо на точку А", "uk")


def test_ukrainian_words():
    """Слова-маркеры: увага, дякую, що, будь ласка, ні, зараз, щось"""
    for text in ["Увага на карту!", "дякую", "що там?", "будь ласка", "ні", "зараз буду", "щось не так"]:
        check(text, "uk")


def test_tak_is_not_marker():
    """«так» маркером не считается: «так, идём на B» -> русский"""
    check("так, идём на B", "ru")


def test_russian():
    """Обычный русский остаётся русским"""
    for text in ["привет всем", "кто на A? помогите", "спасибо"]:
        check(text, "ru")


def test_asian_scripts():
    """Китайский, японский, корейский по буквам"""
    check("小心右边有坦克", "zh")
    check("ありがとう！", "ja")
    check("좋은 게임", "ko")


def test_latin_unknown():
    """Латиница по буквам не определяется (решает переводчик)"""
    check("cap C please", None)


def test_chat_modes():
    """Режимы чата из игры на русском и украинском -> «всем», «команде», «отряду»"""
    # b0.8: режим приводится к коду, а название берётся из языка интерфейса (здесь русский).
    for raw, expected in [("Всі", "всем"), ("Команда", "команде"), ("загін", "отряду"),
                          ("All", "всем"), ("Team", "команде"), ("Squad", "отряду"), ("все", "всем")]:
        equal(source_war_thunder.mode_name(raw), expected, f"режим «{raw}»")
