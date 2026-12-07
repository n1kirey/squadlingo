"""Словарь сленга: импорт без перезаписи, поиск в сообщении"""

import json
import os

import slang
from helpers import DATA, SOURCES, Skip, equal


def test_merge_only_new():
    """Импорт добавляет только новые записи, ваши значения не меняются"""
    mine = {"gg": "моё значение", "rtb": "на базу"}
    merged, added = slang.merge(mine, {"GG": "хорошая игра", "o7": "салют", "rtb": "другое"})
    equal(merged["gg"], "моё значение", "значение gg")
    equal(merged["rtb"], "на базу", "значение rtb")
    equal(merged.get("o7"), "салют", "новая запись o7")
    equal(added, 1, "добавлено")


def test_import_slang_file():
    """Готовый файл сленга War Thunder (tests/data) читается и добавляется"""
    path = os.path.join(DATA, "war_thunder_slang_extra.json")
    data = slang.load(path)
    assert isinstance(data, dict) and data, "файл пустой или не словарь"
    merged, added = slang.merge({}, data)
    equal(added, len(data), "добавлено из файла")


def test_whole_and_explain():
    """«GG!» = gg целиком; «rtb pls» -> пояснение rtb"""
    dictionary = {"gg": "хорошая игра", "rtb": "вернуться на базу"}
    equal(slang.whole(dictionary, "GG!"), "хорошая игра", "целиком")
    equal(slang.explain(dictionary, "rtb pls"), ["rtb = вернуться на базу"], "пояснение")


def test_default_dictionary_is_valid():
    """Стандартные словари в profiles читаются"""
    folder = os.path.join(SOURCES, "profiles")
    for name in os.listdir(folder):
        if name.endswith("_slang.json"):
            with open(os.path.join(folder, name), encoding="utf-8") as file:
                assert isinstance(json.load(file), dict), name
