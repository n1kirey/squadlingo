"""Защита игровых меток от перевода"""

import protect
from helpers import equal

SETTINGS = {"vehicles": ["Tiger II", "IS-2"]}


def test_grid_and_points():
    """«go B, tank at D5»: B и D5 прячутся"""
    text, saved = protect.hide("go B, tank at D5", SETTINGS)
    equal(sorted(saved.values()), ["B", "D5"], "спрятанные метки")
    assert "B" not in text.replace("[", "").replace("]", "") or "[" in text, text


def test_point_only_as_word():
    """Буква внутри слова («Bob», «Alpha») не трогается"""
    text, saved = protect.hide("Bob and Alpha", SETTINGS)
    equal(saved, {}, "спрятанные метки")
    equal(text, "Bob and Alpha", "текст")


def test_lowercase_not_point():
    """Маленькая «a» — это английский артикль, не точка"""
    equal(protect.hide("a lot of tanks", SETTINGS)[1], {}, "спрятанные метки")


def test_vehicles_from_profile():
    """Техника только из списка профиля: Tiger II прячется, Panther (нет в списке) — нет"""
    text, saved = protect.hide("Tiger II and Panther", SETTINGS)
    equal(list(saved.values()), ["Tiger II"], "спрятанные метки")
    assert "Panther" in text, text


def test_numbers():
    """Отдельные числа прячутся"""
    equal(sorted(protect.hide("100 hp left", SETTINGS)[1].values()), ["100"], "спрятанные метки")


def test_restore():
    """После перевода метки возвращаются на место"""
    text, saved = protect.hide("jedziemy na B, czołg w D5", SETTINGS)
    translated = text.replace("jedziemy na", "едем на").replace("czołg w", "танк в")
    equal(protect.restore(translated, saved), "едем на B, танк в D5", "перевод")


def test_lost_placeholder():
    """Если переводчик потерял метку — None (тогда программа переводит без защиты)"""
    text, saved = protect.hide("go B", SETTINGS)
    equal(protect.restore("иди", saved), None, "результат")


def test_disabled():
    """«enabled: false» в профиле выключает защиту"""
    equal(protect.hide("go B", {"enabled": False})[1], {}, "спрятанные метки")
