# Общее для проверок.

import os

import paths

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = os.path.dirname(HERE)
DATA = os.path.join(HERE, "data")
# Эталонные кадры чата для проверки OCR: синтетические, ники выдуманные (data/make_screens.py).
SCREENS = os.path.join(DATA, "screens")
# Свои настоящие скриншоты игры (в репозиторий не попадают): папка в переменной <APP_NAME>_SCREENS.
# Без неё проверка на своих скриншотах пропускается.
USER_SCREENS = os.environ.get(paths.env("SCREENS"), "")


class Skip(Exception):
    """Проверку нельзя выполнить (нет интернета, нет файлов) — это не ошибка программы."""


def equal(got, expected, what):
    assert got == expected, f"{what}: ожидалось {expected!r}, получилось {got!r}"


class FakeTranslator:
    """Выдуманный переводчик вместо Google: без интернета и всегда одинаково.
    answers: {текст: (перевод, язык, уверенность)}. Незнакомый текст -> «[ru] текст»."""

    def __init__(self, answers=None):
        self.answers = answers or {}
        self.calls = []

    def __call__(self, text, source_lang, target_lang):
        self.calls.append((text, source_lang, target_lang))
        translated, lang, confidence = self.answers.get(text, ("[ru] " + text, "en", 0.95))
        if source_lang != "auto":
            lang, confidence = source_lang, 1.0
        return {"text": translated, "detected": lang, "confidence": confidence}


def use_fake_translator(fake):
    """Подменяет Google и MyMemory выдуманным переводчиком, режим «только Google»."""
    import translator_google
    import translator_mymemory
    import translators
    translator_google.translate = fake
    translator_mymemory.translate = fake
    use_chain(["google"])
    translators.clear_cache()


def use_chain(names, **changes):
    """Включает только переводчики names (в этом порядке). changes — другие поля настроек."""
    import translators
    import copy
    config = copy.deepcopy(translators.settings.config)    # адреса и модели оставляем
    config["order"] = names + [n for n in config["order"] if n not in names]
    config["enabled"] = {n: True for n in names}
    config.update(changes)
    translators.set_config(config)
