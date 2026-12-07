"""b0.5: слои сленга, игры из файлов, автовыбор игры, лог-файл, OCR без лишней работы"""

import json
import os
import shutil
import tempfile
import time

import paths
import processes
import slang
import source_log
import source_screen
from helpers import equal
from PIL import Image


# ---------- слои сленга ----------

def test_game_slang_wins():
    """Значение игры главнее общего: heat в War Thunder — снаряд"""
    common = {"heat": "жара", "gg": "хорошая игра"}
    game = {"HEAT": "кумулятивный снаряд"}
    merged = slang.combine(common, game)
    equal(slang.whole(merged, "heat"), "кумулятивный снаряд", "значение heat")
    equal(slang.whole(merged, "gg"), "хорошая игра", "общее gg")


def test_common_slang_file():
    """Стандартный общий словарь читается и в нём есть gg, brb, tbh"""
    data = slang.load(os.path.join(paths.bundled("profiles"), paths.COMMON_SLANG))
    for key in ("gg", "brb", "tbh"):
        assert key in data, f"нет «{key}» в общем словаре"


def test_backup_before_layers():
    """Перед появлением общего словаря словари игрока копируются в backup_b0.4"""
    old = (paths.PROFILES, paths.BACKUP_B04)
    folder = tempfile.mkdtemp()
    try:
        paths.PROFILES = os.path.join(folder, "profiles")
        paths.BACKUP_B04 = os.path.join(folder, "backup_b0.4")
        os.makedirs(paths.PROFILES)
        slang.save(os.path.join(paths.PROFILES, "war_thunder_slang.json"), {"rtb": "на базу"})
        equal(paths.backup_slang(), True, "копия сделана")
        equal(slang.load(os.path.join(paths.BACKUP_B04, "war_thunder_slang.json")), {"rtb": "на базу"}, "копия")
        slang.save(os.path.join(paths.PROFILES, "war_thunder_slang.json"), {})
        equal(paths.backup_slang(), False, "повторная копия (не должна перезаписывать)")
        equal(slang.load(os.path.join(paths.BACKUP_B04, "war_thunder_slang.json")), {"rtb": "на базу"}, "копия")
    finally:
        paths.PROFILES, paths.BACKUP_B04 = old
        shutil.rmtree(folder, ignore_errors=True)


# ---------- игры из файлов ----------

def test_games_from_files():
    """Новая игра — один JSON в profiles; фразы и сленг играми не считаются"""
    folder = tempfile.mkdtemp()
    try:
        for name in ("war_thunder.json", "helldivers_2.json"):
            shutil.copy(os.path.join(paths.bundled("profiles"), name), folder)
        with open(os.path.join(folder, "my_game.json"), "w", encoding="utf-8") as file:
            json.dump({"name": "Моя игра", "source": {"type": "screen"}}, file)
        for extra in ("my_game_slang.json", "my_game_phrases.json", paths.COMMON_SLANG):
            with open(os.path.join(folder, extra), "w", encoding="utf-8") as file:
                file.write("{}")
        equal(list(paths.games(folder)), ["War Thunder", "Helldivers 2", "Моя игра"], "игры")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# ---------- автовыбор игры ----------

GAMES = {"War Thunder": "aces.exe", "Helldivers 2": "helldivers2.exe"}


def test_switch_when_game_starts():
    """Запустили Helldivers 2 — переключаемся на неё"""
    watcher = processes.GameWatcher(GAMES, {"explorer.exe": [1]})
    equal(watcher.check("War Thunder", {"explorer.exe": [1], "helldivers2.exe": [5]}), "Helldivers 2", "игра")


def test_no_switch_when_game_closes():
    """Игру закрыли — профиль не меняется"""
    watcher = processes.GameWatcher(GAMES, {"aces.exe": [3]})
    equal(watcher.check("War Thunder", {}), None, "переключение")


def test_no_switch_with_two_games():
    """Запущены две игры сразу — ничего не переключаем"""
    watcher = processes.GameWatcher(GAMES, {"aces.exe": [3]})
    equal(watcher.check("War Thunder", {"aces.exe": [3], "helldivers2.exe": [5]}), None, "переключение")
    equal(watcher.check("War Thunder", {"aces.exe": [3], "helldivers2.exe": [5]}), None, "второй раз")


def test_no_switch_same_game():
    """Запустилась та же игра, что выбрана — ничего не делаем"""
    watcher = processes.GameWatcher(GAMES, {})
    equal(watcher.check("War Thunder", {"aces.exe": [3]}), None, "переключение")


def test_real_process_list():
    """Список процессов Windows читается (в нём есть сам Python)"""
    names = processes.running()
    assert any(name.startswith("python") for name in names), "python.exe не найден в списке процессов"
    equal(processes.is_minimized("нет_такой_игры.exe"), False, "свёрнута ли незапущенная игра")


# ---------- лог-файл ----------

def test_log_reads_only_new_lines():
    """Лог-файл: старые строки пропускаются, новые читаются, недописанная ждёт"""
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "chat.log")
    try:
        with open(path, "w", encoding="utf-8") as file:
            file.write("Old: старое сообщение\n")
        source = source_log.LogFileSource({"log": {"path": path}})
        equal(source.read_new(), [], "при запуске")
        with open(path, "a", encoding="utf-8") as file:
            file.write("[12:34] Ivan: привет\nPetr joined the game\n12:35\nBob: недопис")
        got = [(m["nick"], m["text"]) for m in source.read_new()]
        equal(got, [("Ivan", "привет")], "новые строки")
        with open(path, "a", encoding="utf-8") as file:
            file.write("анная строка\n")
        equal([(m["nick"], m["text"]) for m in source.read_new()], [("Bob", "недописанная строка")], "дописанная")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_log_encoding_and_rewrite():
    """Лог-файл: кодировка cp1251 и файл, который начали писать заново"""
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "chat.log")
    try:
        with open(path, "w", encoding="cp1251") as file:
            file.write("Old: старое сообщение, которое длиннее нового\n")
        source = source_log.LogFileSource({"log": {"path": path, "encoding": "cp1251"}})
        source.read_new()
        with open(path, "w", encoding="cp1251") as file:          # файл перезаписан, он короче
            file.write("Вася: здорово\n")
        equal([(m["nick"], m["text"]) for m in source.read_new()], [("Вася", "здорово")], "после перезаписи")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_log_missing_file():
    """Лог-файла нет — понятное сообщение, без ошибки"""
    source = source_log.LogFileSource({"log": {"path": "C:/нет/такого/файла.log"}})
    equal(source.read_new(), [], "сообщения")
    assert "нет файла" in source.describe(), source.describe()


# ---------- OCR без лишней работы ----------

class FakeEngine:
    def __init__(self, rows):
        self.rows = rows
        self.calls = 0

    def read_boxes(self, image):
        self.calls += 1
        return [(0, i * 20, 300, i * 20 + 16, text) for i, text in enumerate(self.rows)]


def test_same_image_not_recognized_twice():
    """Ту же картинку второй раз не распознаём"""
    source = source_screen.ScreenSource({"screen": {}})
    source.engine = FakeEngine(["Ivan: help"])
    image = Image.new("RGB", (120, 60), "gray")
    source.recognize(image)
    source.recognize(image)
    equal(source.engine.calls, 1, "распознаваний")


def test_analyze_kinds():
    """«Проверить область»: каждая строка получает понятный вид"""
    source = source_screen.ScreenSource({"screen": {}})
    source.engine = FakeEngine(["хвост без ника", "Ivan: help", "на точке B", "Petr покинул бой",
                                "12:34", "ОТКРЫТЬ ЧАТ"])
    kinds = [row["kind"] for row in source.analyze(Image.new("RGB", (120, 140)))]
    equal(kinds, ["orphan", "message", "continuation", "system", "time", "anchor"], "виды строк")


def test_contrast():
    """Контраст: цветной текст становится серым и контрастным"""
    image = Image.new("RGB", (40, 20), (90, 60, 60))
    image.paste((110, 90, 90), (10, 5, 30, 15))
    prepared = source_screen.prepare(image)
    low, high = prepared.convert("L").getextrema()
    assert high - low > 150, f"контраст слабый: {low}..{high}"


def test_read_once_hotkey_mode():
    """Режим «только по клавише»: без клавиши снимков нет, по клавише — один"""
    shots = []
    image = Image.new("RGB", (400, 200))

    def grab():
        shots.append(1)
        return image
    source = source_screen.ScreenSource({"screen": {"read_mode": "hotkey", "use_anchor": False,
                                                    "regions": [{"name": "чат", "box": [0, 0, 1, 1]}]}},
                                        grab=grab)
    source.engine = FakeEngine(["Ivan: help"])
    source.read_new()                      # запускает поток
    time.sleep(1.2)
    equal(len(shots), 0, "снимков без клавиши")
    source.read_once()
    deadline = time.time() + 5
    found = []
    while time.time() < deadline and not found:
        time.sleep(0.1)
        found = source.read_new()
    source.stop()
    equal(len(shots), 1, "снимков по клавише")
    equal([(m["nick"], m["text"]) for m in found], [("Ivan", "help")], "сообщения")


def test_paused_when_minimized():
    """Пока игра свёрнута, снимков нет"""
    shots = []
    source = source_screen.ScreenSource({"screen": {"poll_idle_seconds": 0.1, "poll_seconds": 0.1}},
                                        grab=lambda: shots.append(1) or Image.new("RGB", (10, 10)),
                                        is_paused=lambda: True)
    source.engine = FakeEngine([])
    source.read_new()
    time.sleep(0.8)
    source.stop()
    equal(len(shots), 0, "снимков")
    assert "свёрнута" in source.describe(), source.describe()
