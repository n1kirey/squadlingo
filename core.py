# Модуль «Ядро»: определяет язык сообщения, помнит язык каждого ника
# и решает, что и с какого языка переводить.
#
# Правила (из плана):
#   - Китайский, японский, корейский, русский и украинский узнаём по буквам.
#   - Латиницу определяет переводчик; если он не уверен,
#     показываем оригинал с пометкой «язык не определён».
#   - Язык ника запоминается, пока программа открыта.
#   - Ручной выбор языка всегда важнее автоопределения.
#   - Если переводчик не уверен в языке короткого сообщения, берём язык,
#     который уже встречался в этом бою («языковой фон боя»). Уверенное
#     определение фон не перебивает.
#   - Игровые метки (квадраты карты, точки, числа, техника) перед переводом
#     прячутся и потом возвращаются (protect.py).
#   - Языки из «не переводить» (по умолчанию русский и украинский) показываются
#     как есть, без запроса к переводчику. Ручной выбор языка у ника это перебивает.
#   - ИИ может получать несколько прошлых сообщений как контекст (настройка).

import re
from collections import Counter, deque

import filters
import protect
import slang
import translators
from ui import t

# Ниже этой уверенности переводчика считаем, что язык не определён.
MIN_CONFIDENCE = 0.7

# Слова, по которым украинский отличается от русского (кроме букв і, ї, є, ґ).
# «так» сюда не входит: в русском оно тоже есть.
UKRAINIAN_WORDS = {"увага", "що", "щось", "дякую", "ні", "зараз", "будь ласка",
                   "будь-ласка", "чому", "треба", "дуже", "добре", "хлопці", "давай-но"}

# Языковой фон боя: сколько последних уверенно определённых сообщений помнить.
BATTLE_MEMORY = 30
BATTLE_MAX_WORDS = 2   # фон боя только для коротких сообщений
# Язык ответа «Всем» берём из боя, только если он заметно чаще второго (в 1,5 раза).
REPLY_LEAD = 1.5


def nick_key(nick):
    """Ник для памяти языков: «Ivan» и «ivan » — один и тот же игрок."""
    return (nick or "").strip().lower()


def language_code(code):
    """Похоже ли на код языка от переводчика: 'it', 'cs', 'zh-CN'. Иначе None."""
    if isinstance(code, str) and re.fullmatch(r"[a-z]{2,3}(-[A-Za-z]{2,4})?", code) and code != "und":
        return code
    return None


def detect_by_letters(text):
    """Определяет язык по алфавиту. Возвращает код языка или None,
    если текст латиницей (тогда решает переводчик)."""
    if re.search(r"[가-힯ᄀ-ᇿ]", text):
        return "ko"  # корейский хангыль
    if re.search(r"[぀-ヿ]", text):
        return "ja"  # японская кана
    if re.search(r"[一-鿿]", text):
        return "zh"  # иероглифы без каны: китайский
    if re.search(r"[а-яёА-ЯЁіїєґІЇЄҐ]", text):
        if re.search(r"[іїєґІЇЄҐ]", text) or has_ukrainian_word(text):
            return "uk"
        return "ru"
    return None


def has_ukrainian_word(text):
    words = re.findall(r"[а-яёіїєґ'-]+", text.lower())
    if any(word in UKRAINIAN_WORDS for word in words):
        return True
    return any(" " in phrase and phrase in " ".join(words) for phrase in UKRAINIAN_WORDS)


class Core:
    def __init__(self, profile):
        self.profile = profile           # тот же словарь, что у окна: правки видны сразу
        self.my_language = profile.get("my_language", "ru")
        self.my_nick = profile.get("my_nick", "").strip().lower()
        # Память по нику: ник -> {"lang": код, "manual": True/False}
        self.nick_memory = {}
        # Словарь сленга: {"gg": "хорошая игра", ...}. Задаётся из main.py.
        self.slang = {}
        # Метки, которые не переводим (раздел "protect" профиля).
        self.protect = protect.settings_with_defaults(profile.get("protect"))
        # Языки последних уверенно определённых сообщений боя.
        self.battle = deque(maxlen=BATTLE_MEMORY)
        # Последние сообщения чата «ник: текст» — контекст для ИИ.
        self.recent = deque(maxlen=5)

    def set_manual_language(self, nick, lang):
        """Игрок сам выбрал язык для ника. lang=None означает «снова АВТО»."""
        if lang is None:
            self.nick_memory.pop(nick_key(nick), None)
        else:
            self.nick_memory[nick_key(nick)] = {"lang": lang, "manual": True}

    def language_of(self, nick):
        """Известный язык игрока или None."""
        memory = self.nick_memory.get(nick_key(nick))
        return memory["lang"] if memory else None

    def known_languages(self):
        """Все языки игроков этого боя (кроме нашего)."""
        langs = {m["lang"] for m in self.nick_memory.values()}
        langs.discard(self.my_language)
        return langs

    def clear_battle(self):
        """Новый бой (окно очистили): фон языков начинается заново."""
        self.battle.clear()

    def battle_language(self, guess):
        """Язык из фона боя для неуверенного сообщения или None.
        Если догадка переводчика уже встречалась в бою — берём её,
        иначе самый частый язык боя."""
        counts = Counter(lang for lang in self.battle if lang != self.my_language)
        if not counts:
            return None
        if guess in counts:
            return guess
        return counts.most_common(1)[0][0]

    def reply_language(self, default):
        """Язык ответа «Всем»: самый частый язык этого боя (кроме нашего и языков из
        «не переводить»). Если боя ещё нет или языки идут примерно поровну — default."""
        skip = set(translators.skip_languages()) | {self.my_language}
        counts = Counter(lang for lang in self.battle if lang not in skip).most_common(2)
        if not counts:
            return default
        if len(counts) == 2 and counts[0][1] < counts[1][1] * REPLY_LEAD:
            return default                     # примерно поровну: не гадаем
        return counts[0][0]

    def translate_reply(self, text, lang):
        """Переводит наш ответ на язык собеседника. Ошибка -> TranslateError."""
        if lang == self.my_language:
            return text
        return translators.translate(text, self.my_language, lang)["text"]

    def is_manual(self, nick):
        memory = self.nick_memory.get(nick_key(nick))
        return bool(memory and memory["manual"])

    def context(self):
        """Прошлые сообщения для ИИ или None, если контекст выключен."""
        size = translators.context_size()
        return list(self.recent)[-size:] if size and self.recent else None

    def process(self, message):
        """Переводит сообщение и добавляет пояснения сленга (см. _process).
        Чёрный список: «скрывать» -> message["hidden"] = True (без перевода),
        «не переводить» -> оригинал без запроса к переводчику.
        Подсветка обращений -> message["mention"] = True."""
        action = filters.blacklist_action(message, self.profile.get("blacklist"))
        if action:
            message.update(lang=None, translation=None, note="", manual=False, slang=[],
                           by=t("core.blacklisted"), hidden=action == "hide")
            return message
        try:
            self._process_with_slang(message)
        finally:
            self.recent.append(f"{message['nick']}: {message['text']}")
        ocr = self.profile.get("source", {}).get("type") == "screen"
        message["mention"] = filters.is_mention(message, self.profile, ocr=ocr)
        return message

    def set_my_nick(self, nick):
        self.my_nick = (nick or "").strip().lower()

    def back_translate(self, translated, lang):
        """Обратный перевод нашего ответа на наш язык (проверить, как он звучит).
        None, если ответ и так на нашем языке. Ошибка -> TranslateError."""
        if lang == self.my_language:
            return None
        return translators.translate(translated, lang, self.my_language)["text"]

    def protect_settings(self):
        """Настройки защиты меток + названия из словаря сленга (dc -> Discord)."""
        return dict(self.protect, names=slang.names(self.slang))

    def _process_with_slang(self, message):
        message["slang"] = []
        memory = self.nick_memory.get(nick_key(message["nick"]))
        known = memory["lang"] if memory else None

        # Сленг относится к английскому чату. У игрока с другим известным
        # языком словарь не применяем: польское «ty» значит «ты», а не «спасибо».
        if known in (None, "en") and not (self.my_nick and message["nick"].lower() == self.my_nick):
            meaning = slang.whole(self.slang, message["text"])
            if meaning:
                message.update(lang=known or "en", translation=meaning, note="",
                               manual=bool(memory and memory["manual"]))
                message["slang"] = [t("core.from_slang")]
                return message

        self._process(message)
        if message["lang"] in (None, "en"):
            message["slang"] = slang.explain(self.slang, message["text"])
        return message

    def _process(self, message):
        """Принимает сообщение {"nick", "text", ...} и дописывает в него:
            lang        — код языка или None (не определён)
            translation — перевод или None
            note        — пояснение для окна (ошибка, «не определён» и т.п.)
        """
        nick = message["nick"]
        text = message["text"]
        message["lang"] = None
        message["translation"] = None
        message["note"] = ""
        message["manual"] = False
        message["by"] = ""        # пометка, если перевёл запасной переводчик

        # Свои сообщения не переводим.
        if self.my_nick and nick.lower() == self.my_nick:
            message["lang"] = self.my_language
            message["own"] = True
            return message

        memory = self.nick_memory.get(nick_key(nick))

        # 1. Ручной выбор важнее всего.
        if memory and memory["manual"]:
            message["manual"] = True
            return self._translate(message, memory["lang"], manual=True)

        # 2. Язык по буквам (иероглифы, кана, хангыль, кириллица).
        lang = detect_by_letters(text)
        # Японская фраза из одних иероглифов (без каны) похожа на китайскую:
        # если игрок раньше писал по-японски, оставляем японский.
        if lang == "zh" and memory and memory["lang"] == "ja":
            lang = "ja"
        if lang:
            self.nick_memory[nick_key(nick)] = {"lang": lang, "manual": False}
            self.battle.append(lang)
            return self._translate(message, lang)

        # 3. Латиница: пусть переводчик определит язык сам.
        hidden, saved = protect.hide(text, self.protect_settings())
        if not re.search(r"[^\W\d_]", hidden):
            return message           # одни метки и числа («B», «D5»): переводить нечего
        try:
            result = translators.translate(hidden, "auto", self.my_language, context=self.context())
        except translators.TranslateError as error:
            message["note"] = t("core.translate_error", error=error)
            return message

        detected = result["detected"]
        # Любой код языка, который вернул переводчик (итальянский, чешский…),
        # а не только языки из списка в languages.py.
        detected = language_code(detected)
        sure = result["confidence"] >= MIN_CONFIDENCE and detected is not None

        if sure:
            message["lang"] = detected
            self.nick_memory[nick_key(nick)] = {"lang": detected, "manual": False}
            self.battle.append(detected)
            if detected == self.my_language or detected in translators.skip_languages():
                return message  # уже на нашем языке или язык из «не переводить»
            translated = protect.restore(result["text"], saved)
            if translated is None:   # переводчик потерял метку: переводим без защиты
                return self._translate(message, detected, protected=False)
            message["translation"] = translated
            self._mark(message, result)
            return message

        # Не уверены. Если раньше этот игрок писал на понятном языке, берём его.
        if memory:
            return self._translate(message, memory["lang"])

        # Иначе для короткого сообщения (1–2 слова) — язык, который уже
        # встречался в этом бою. Длинную фразу наугад не переводим.
        lang = self.battle_language(detected) if len(hidden.split()) <= BATTLE_MAX_WORDS else None
        if lang:
            self._translate(message, lang)
            message["by"] = (t("core.battle_language") + (" · " + message["by"] if message["by"] else ""))
            return message

        message["note"] = t("core.unknown_language")
        return message

    def _translate(self, message, lang, protected=True, manual=False):
        """Переводит сообщение с известного языка lang на наш язык.
        manual: язык выбран игроком вручную (тогда «не переводить» не действует)."""
        message["lang"] = lang
        if lang == self.my_language:
            return message
        if not manual and lang in translators.skip_languages():
            return message           # язык из «не переводить»: показываем как есть
        text, saved = protect.hide(message["text"], self.protect_settings()) if protected else (message["text"], {})
        if not re.search(r"[^\W\d_]", text):
            return message           # одни метки и числа: переводить нечего
        try:
            result = translators.translate(text, lang, self.my_language, context=self.context())
            translated = protect.restore(result["text"], saved)
            if translated is None:   # переводчик потерял метку: переводим без защиты
                return self._translate(message, lang, protected=False, manual=manual)
            message["translation"] = translated
            self._mark(message, result)
        except translators.TranslateError as error:
            message["note"] = t("core.translate_error", error=error)
        return message

    def _mark(self, message, result):
        """Если сработал запасной переводчик, пишем это мелко под сообщением."""
        if result.get("fallback"):
            message["by"] = t("core.fallback_by", name=translators.short_name(result["by"]))
