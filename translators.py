# Модуль «Переводчик»: цепочка переводчиков, запасной при ошибке, кэш и расход.
#
# Настройки общие для всех игр: %APPDATA%\<APP_NAME>\translators.json
#   "order":    порядок цепочки, например ["openai", "deepl", "google", "mymemory"];
#   "enabled":  какие переводчики включены;
#   "options":  поля каждого (адрес, модель, регион, контекст, «коротко»);
#   "limits":   дневной лимит символов (0 — без лимита);
#   "skip_languages": языки, которые не переводим (по умолчанию русский и украинский).
# Ключи лежат отдельно, зашифрованными (keystore.py, DPAPI).
#
# Переводчик пропускается и берётся следующий, если он:
#   - не ответил вовремя или вернул ошибку;
#   - вернул пустой перевод или текст без изменений, хотя языки разные;
#   - исчерпал свой дневной лимит (тогда до завтра).
#
# Кэш переводов хранится на диске (%APPDATA%\<APP_NAME>\cache.json). В ключе кэша —
# включённые переводчики по порядку (и модель ИИ), языки и текст: при смене языка
# или переводчика старый перевод не придёт. Кэш очищается, когда меняется
# словарь сленга. Переводы с контекстом (для ИИ) в кэш не кладём.

import copy
import json
import os
import threading
import time

import keystore
import paths
import slang
import translator_deepl
import translator_google
import translator_google_cloud
import translator_libre
import translator_microsoft
import translator_mymemory
import translator_openai
from ui import t


class Engine:
    def __init__(self, name, module, needs_key=False, key_optional=False, free=False,
                 fields=(), note=False):
        self.name = name
        self.module = module
        self.needs_key = needs_key          # без ключа не работает
        self.key_optional = key_optional    # ключ можно указать, но не обязательно
        self.free = free                    # бесплатный без ключа (счётчик не нужен)
        self.fields = fields                # поля в окне настроек: address, model, region
        self.has_note = note                # есть ли подсказка в окне настроек

    @property
    def title(self):
        """Название в окне настроек (на языке интерфейса)."""
        return t("engine." + self.name)

    @property
    def note(self):
        """Подсказка в окне настроек или пустая строка."""
        return t("engine." + self.name + ".note") if self.has_note else ""


# Названия и подсказки — в файлах языков интерфейса: engine.<имя> и engine.<имя>.note.
ENGINES = {e.name: e for e in [
    Engine("openai", translator_openai, key_optional=True, fields=("address", "model"), note=True),
    Engine("deepl", translator_deepl, needs_key=True, note=True),
    Engine("google_cloud", translator_google_cloud, needs_key=True, note=True),
    Engine("microsoft", translator_microsoft, needs_key=True, fields=("region",), note=True),
    Engine("libre", translator_libre, key_optional=True, fields=("address",), note=True),
    Engine("google", translator_google, free=True),
    Engine("mymemory", translator_mymemory, free=True),
]}


def short_name(name):
    """Короткое название переводчика для пометок: «ИИ», «Google»…"""
    return t("engine_short." + name)


DEFAULTS = {
    "order": ["openai", "deepl", "google_cloud", "microsoft", "libre", "google", "mymemory"],
    "enabled": {"google": True, "mymemory": True},
    "options": {
        "openai": {"address": "http://localhost:11434", "model": "", "context": 0, "short": False},
        "microsoft": {"region": ""},
        "libre": {"address": "http://localhost:5000"},
    },
    "limits": {},
    "skip_languages": ["ru", "uk"],
}

# Если ИИ не ответил, не дёргаем его минуту, чтобы не ждать на каждом сообщении
# (например, Ollama закрыта).
PAUSE_SECONDS = 60
# Сколько ждать ИИ в цепочке, потом сразу следующий переводчик.
AI_TIMEOUT_SECONDS = 4
TIMEOUT_SECONDS = 8

CACHE_PATH = os.path.join(paths.DATA, "cache.json")
CACHE_LIMIT = 5000          # переводов в кэше; самые старые выбрасываются
CACHE_SAVE_SECONDS = 10     # как часто сбрасывать кэш на диск


class TranslateError(Exception):
    """Не сработал ни один переводчик."""


class Settings:
    config = copy.deepcopy(DEFAULTS)
    game = "War Thunder"      # название игры для подсказки ИИ
    slang = {}                # словарь сленга игры: подсказки для ИИ


settings = Settings()
_cache = {}               # ключ (см. cache_key) -> результат
_cache_lock = threading.Lock()
_cache_loaded = False
_cache_dirty = False
_cache_saved_at = 0
_paused_until = {}        # переводчик -> время, до которого его не трогаем
_usage_lock = threading.Lock()


# ---------- настройки ----------

def config_path():
    return os.path.join(paths.DATA, "translators.json")


def with_defaults(config):
    result = copy.deepcopy(DEFAULTS)
    if "enabled" in config:
        result["enabled"] = dict(config["enabled"])   # выключенные по умолчанию не включаем обратно
    result["limits"].update(config.get("limits", {}))
    for name, options in config.get("options", {}).items():
        result["options"].setdefault(name, {}).update(options)
    order = [n for n in config.get("order", []) if n in ENGINES]
    result["order"] = order + [n for n in DEFAULTS["order"] if n not in order]
    if "skip_languages" in config:
        result["skip_languages"] = list(config["skip_languages"])
    return result


def migrate_from_profile(profile):
    """Первый запуск b0.4: переносим настройку локальной модели из профиля игры."""
    config = copy.deepcopy(DEFAULTS)
    local = profile.get("local_model", {})
    mode = profile.get("translator", "auto")
    if local.get("model"):
        config["options"]["openai"].update(address=local.get("address", "http://localhost:11434"),
                                           model=local["model"])
        config["enabled"]["openai"] = bool(local.get("enabled")) or mode == "local"
    if mode == "google":
        config["enabled"] = {"google": True}
    elif mode == "mymemory":
        config["enabled"] = {"mymemory": True}
    elif mode == "local" and local.get("model"):
        config["enabled"] = {"openai": True}
    return config


def load_config(profile=None):
    try:
        with open(config_path(), encoding="utf-8") as file:
            return with_defaults(json.load(file))
    except (OSError, ValueError):
        config = migrate_from_profile(profile or {})
        save_config(config)
        return config


def save_config(config):
    os.makedirs(paths.DATA, exist_ok=True)
    with open(config_path(), "w", encoding="utf-8") as file:
        json.dump(config, file, ensure_ascii=False, indent=4)


def configure(profile):
    """Берёт общие настройки переводчиков (и название игры из профиля)."""
    settings.config = load_config(profile)
    settings.game = profile.get("name", "War Thunder")
    load_cache()      # кэш не очищаем: переводчики и так входят в ключ


def set_config(config):
    settings.config = with_defaults(config)
    save_config(settings.config)
    _paused_until.clear()     # после сохранения настроек пробуем все переводчики заново


def options(name):
    return settings.config["options"].get(name, {})


def chain():
    """Включённые переводчики по порядку."""
    return [n for n in settings.config["order"] if settings.config["enabled"].get(n)]


def skip_languages():
    return set(settings.config.get("skip_languages", []))


def context_size():
    """Сколько прошлых сообщений давать ИИ (0 — выключено)."""
    if "openai" not in chain():
        return 0
    return max(0, min(5, int(options("openai").get("context", 0) or 0)))


# ---------- расход за день ----------

def usage_path():
    return os.path.join(paths.DATA, "usage.json")


def usage_today():
    """{переводчик: символов сегодня}."""
    try:
        with open(usage_path(), encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError):
        return {}
    return data.get("chars", {}) if data.get("date") == time.strftime("%Y-%m-%d") else {}


def add_usage(name, chars):
    with _usage_lock:
        chars_today = usage_today()
        chars_today[name] = chars_today.get(name, 0) + chars
        try:
            os.makedirs(os.path.dirname(usage_path()), exist_ok=True)
            with open(usage_path(), "w", encoding="utf-8") as file:
                json.dump({"date": time.strftime("%Y-%m-%d"), "chars": chars_today}, file)
        except OSError:
            pass


def over_limit(name, chars=0):
    limit = int(settings.config["limits"].get(name, 0) or 0)
    return limit > 0 and usage_today().get(name, 0) + chars > limit


# ---------- кэш на диске ----------

def cache_key(text, source_lang, target_lang):
    """Включённые переводчики по порядку, модель и адрес ИИ (и игра — она есть в подсказке
    для ИИ) входят в ключ: сменили что-то из этого — переводим заново."""
    names = chain()
    who = ",".join(names)
    if "openai" in names:
        ai = options("openai")
        who += (":" + ai.get("model", "") + "@" + ai.get("address", "")
                + (":short" if ai.get("short") else "") + ":" + settings.game)
    if "libre" in names:
        who += ":libre@" + options("libre").get("address", "")
    return f"{who}|{source_lang}|{target_lang}|{text}"


def load_cache():
    global _cache_loaded
    with _cache_lock:
        if _cache_loaded:
            return
        _cache_loaded = True
        try:
            with open(CACHE_PATH, encoding="utf-8") as file:
                _cache.update(json.load(file))
        except (OSError, ValueError):
            pass


def save_cache(force=False):
    """Записывает кэш на диск (не чаще раза в CACHE_SAVE_SECONDS, если не force)."""
    global _cache_dirty, _cache_saved_at
    with _cache_lock:
        if not _cache_dirty or (not force and time.time() - _cache_saved_at < CACHE_SAVE_SECONDS):
            return
        data = dict(_cache)
        _cache_dirty = False
        _cache_saved_at = time.time()
    try:
        os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
        temporary = CACHE_PATH + ".tmp"
        with open(temporary, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False)
        os.replace(temporary, CACHE_PATH)
    except OSError:
        pass


def clear_cache():
    """Очистка (например, после правки словаря сленга)."""
    global _cache_dirty
    load_cache()
    with _cache_lock:
        _cache.clear()
        _cache_dirty = True
    save_cache(force=True)


def remember(key, result):
    global _cache_dirty
    with _cache_lock:
        _cache.pop(key, None)
        _cache[key] = result
        while len(_cache) > CACHE_LIMIT:
            del _cache[next(iter(_cache))]      # самый старый
        _cache_dirty = True
    save_cache()


# ---------- перевод ----------

def call(name, text, source_lang, target_lang, context=None, timeout=None, config_options=None,
         key=None):
    """Перевод одним переводчиком. Ошибка -> исключение с понятной причиной."""
    engine = ENGINES[name]
    if engine.free:
        return engine.module.translate(text, source_lang, target_lang)
    key = keystore.get(name) if key is None else key
    if engine.needs_key and not key:
        raise TranslateError(t("translators.no_key"))
    hints = slang.explain(settings.slang, text) if name == "openai" else None
    return engine.module.translate(
        text, source_lang, target_lang, options=config_options if config_options is not None else options(name),
        key=key, timeout=timeout or (AI_TIMEOUT_SECONDS if name == "openai" else TIMEOUT_SECONDS),
        game=settings.game, hints=hints, context=context)


def looks_wrong(text, result, source_lang, target_lang):
    """Причина, если перевод похож на ошибку, иначе None."""
    translated = result["text"].strip()
    if not translated:
        return t("translators.empty")
    letters = sum(ch.isalpha() for ch in text)
    source = result.get("detected") if source_lang == "auto" else source_lang
    if (letters >= 4 and source != target_lang
            and translated.lower() == text.strip().lower()):
        return t("translators.unchanged")
    return None


def translate(text, source_lang, target_lang, context=None):
    """Переводит по цепочке. Возвращает словарь:
        {"text", "detected", "confidence", "by": кто перевёл, "fallback": True/False}
    context: прошлые сообщения для ИИ (тогда результат не кэшируется).
    Если не сработал никто -> TranslateError с причинами."""
    load_cache()
    use_context = bool(context) and "openai" in chain()
    key = cache_key(text, source_lang, target_lang)
    if not use_context:
        with _cache_lock:
            if key in _cache:
                return _cache[key]

    names = chain()
    if not names:
        raise TranslateError(t("translators.none_enabled"))

    problems = []
    for index, name in enumerate(names):
        if len(names) > 1 and time.time() < _paused_until.get(name, 0):
            problems.append(t("translators.paused", name=short_name(name)))
            continue
        engine = ENGINES[name]
        if not engine.free and over_limit(name, len(text)):
            problems.append(t("translators.limit", name=short_name(name)))
            continue
        try:
            result = call(name, text, source_lang, target_lang,
                          context=context if name == "openai" else None)
        except Exception as error:
            if name == "openai":
                _paused_until[name] = time.time() + PAUSE_SECONDS
            problems.append(f"{short_name(name)}: {error}")
            continue
        if not engine.free:
            add_usage(name, len(text))
        wrong = looks_wrong(text, result, source_lang, target_lang)
        if wrong and index < len(names) - 1:
            problems.append(f"{short_name(name)}: {wrong}")
            continue
        result = dict(result, by=name, fallback=index > 0)
        # В кэш — только перевод главного переводчика цепочки и только без контекста.
        # Иначе перевод запасного (Google) остался бы в кэше навсегда, и ИИ этот текст
        # больше не переводил бы, даже когда снова работает.
        if index == 0 and not use_context:
            remember(key, result)
        return result

    raise TranslateError("; ".join(problems))


def check(name, config_options, key):
    """Кнопка «Проверить»: пробный перевод. Возвращает (успех, текст для окна)."""
    try:
        result = call(name, "Tank behind the house, go to B", "en", "ru",
                      timeout=60 if name == "openai" else 15, config_options=config_options, key=key)
    except Exception as error:
        return False, t("translators.check_failed", error=keystore.hide_in(str(error), [key]))
    return True, t("translators.check_ok", text=result["text"])


def cached(text, source_lang, target_lang):
    """Перевод из кэша без обращения в интернет, или None."""
    with _cache_lock:
        result = _cache.get(cache_key(text, source_lang, target_lang))
    return result["text"] if result else None
