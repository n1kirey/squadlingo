"""Разбор строк чата с экрана: ник, время, системные строки"""

import re

import source_screen
from helpers import equal


def split(text):
    return source_screen.split_nick(text, re.compile(source_screen.DEFAULTS["line_pattern"]))


def test_simple():
    """«Ivan: привет» -> ник Ivan, текст «привет»"""
    equal(split("Ivan: привет"), ("Ivan", "привет"), "разбор")


def test_time_in_brackets():
    """«[12:34] Nick: go B» -> время отбрасывается"""
    equal(split("[12:34] Nick: go B"), ("Nick", "go B"), "разбор")


def test_time_with_seconds():
    """«[12:34:56] [SQ] Bob: help» -> ник с тегом отряда"""
    equal(split("[12:34:56] [SQ] Bob: help"), ("[SQ] Bob", "help"), "разбор")


def test_time_without_brackets():
    """«12:34 Nick: hi» -> время без скобок тоже отбрасывается"""
    equal(split("12:34 Nick: hi"), ("Nick", "hi"), "разбор")


def test_colon_in_text():
    """Двоеточие внутри текста остаётся в тексте"""
    equal(split("Ivan: встречаемся в 12:30"), ("Ivan", "встречаемся в 12:30"), "разбор")


def test_no_nick():
    """Строка без ника -> продолжение прошлого сообщения"""
    equal(split("просто продолжение текста"), (None, "просто продолжение текста"), "разбор")


class FakeEngine:
    """Выдуманное распознавание: возвращает заданные строки сверху вниз."""

    def __init__(self, rows):
        self.rows = rows

    def read_boxes(self, image):
        return [(0, i * 20, 300, i * 20 + 16, text) for i, text in enumerate(self.rows)]


def recognize(rows):
    from PIL import Image
    source = source_screen.ScreenSource({"screen": {}})
    source.engine = FakeEngine(rows)
    return [(m["nick"], m["text"]) for m in source.recognize(Image.new("RGB", (120, 120)))]


def test_continuation():
    """Длинное сообщение в две строки склеивается"""
    equal(recognize(["Ivan: нужна помощь", "на точке B"]), [("Ivan", "нужна помощь на точке B")], "склейка")


def test_system_line_not_glued():
    """Системная строка «покинул бой» пропускается и не приклеивается к сообщению"""
    got = recognize(["Ivan: help", "Игрок Petr покинул бой", "Bob: ok"])
    equal(got, [("Ivan", "help"), ("Bob", "ok")], "сообщения")


def test_after_system_line_no_glue():
    """Строка без ника сразу после системной не приклеивается к прошлому сообщению"""
    got = recognize(["Ivan: help", "Petr joined the game", "какой-то хвост"])
    equal(got, [("Ivan", "help")], "сообщения")


def test_time_only_line():
    """Строка из одного времени («12:34») — не ник «12», а строка без ника; она пропускается"""
    equal(split("12:34"), (None, "12:34"), "разбор")
    equal(recognize(["Ivan: help", "12:34", "Bob: ok"]), [("Ivan", "help"), ("Bob", "ok")], "сообщения")


def test_digits_not_nick():
    """«123: 456» — «ник» из цифр не считается ником"""
    equal(split("123: 456")[0], None, "ник")
