# Модуль «Источник чата»: экран (OCR).
#
# Программа только делает снимки экрана (как программы записи видео)
# и распознаёт на них текст. В игру ничего не отправляется, её память
# и файлы не читаются.
#
# Как работает:
#   1. Где чат: ищем надпись «ОТКРЫТЬ ЧАТ» (Helldivers 2) и берём область над ней.
#      Можно вместо этого (или вместе с этим) задать свои области мышью.
#   2. Раз в poll_seconds делаем снимок и сравниваем уменьшенную копию области
#      с прошлой. Распознаём текст, только если картинка изменилась.
#   3. Область увеличиваем в 2–3 раза (мелкий шрифт читается лучше)
#      и распознаём RapidOCR.
#   4. Каждую строку делим на ник и текст по шаблону из профиля ("line_pattern",
#      понимает время в начале: «[12:34] Nick: текст»). Строка без ника
#      считается продолжением предыдущего сообщения (длинное сообщение в две строки).
#      Системные строки («игрок вышел» и т. п., список "system_phrases")
#      пропускаем и к чужим сообщениям не приклеиваем.
#   5. Строки, которые уже были на экране, повторно не отдаём. Но если одинаковых
#      строк на экране стало больше (игрок второй раз написал «help»), новую отдаём.
#
# Чтобы не мешать игре (b0.5):
#   - распознавание идёт в своём потоке с пониженным приоритетом (окно программы
#     и перевод не тормозят), число ядер для распознавания — настройка "threads";
#   - только процессор, видеокарта остаётся игре;
#   - пока чат не найден, снимок раз в poll_idle_seconds, когда найден — чаще;
#   - картинку, которую уже распознавали, повторно не распознаём;
#   - пока окно игры свёрнуто, снимков не делаем;
#   - режим "read_mode": "hotkey" — читать только по клавише (один снимок, один перевод).
# Перед распознаванием картинка переводится в серый цвет с усилением контраста
# (ники разных цветов читаются одинаково), строки с низкой уверенностью
# перечитываются крупнее.

import ctypes
import difflib
import hashlib
import queue
import re
import threading
import time
from collections import Counter, OrderedDict

from PIL import Image, ImageChops, ImageOps, ImageStat

import ocr_engines
from ui import t

DEFAULTS = {
    "monitor": 1,                        # 1 = основной монитор
    "ocr_lang": "cyrillic",              # cyrillic | ch | korean
    "use_anchor": True,                  # искать чат над надписью
    "anchor_text": "ОТКРЫТЬ ЧАТ",
    "anchor_areas": [[0.55, 0.55, 1.0, 1.0], [0.25, 0.0, 0.75, 0.45]],
    "chat_height": 0.30,                 # высота чата над надписью, доля высоты экрана
    "chat_width": 0.20,                  # ширина чата, доля ширины экрана
    "regions": [],                       # свои области: [{"name": "...", "box": [л, в, п, н]}]
    "scale": 2.5,                        # во сколько раз увеличивать перед распознаванием
    "poll_seconds": 0.5,                 # как часто делать снимок
    "min_ocr_seconds": 1.0,              # не распознавать чаще, чем раз в столько секунд
    "change_threshold": 0.8,             # насколько должна измениться картинка
    "poll_idle_seconds": 1.5,            # как часто искать чат, пока он не найден
    "read_mode": "always",               # always — постоянно, hotkey — только по клавише
    "threads": 2,                        # сколько ядер процессора даём распознаванию
    "contrast": True,                    # серый цвет и усиление контраста перед распознаванием
    "reread_below": 0.75,                # уверенность ниже — перечитать строку крупнее
    # Шаблон строки чата: группы nick и text. Время в начале строки необязательно.
    "line_pattern": r"^\s*(?:\[?\d{1,2}:\d{2}(?::\d{2})?\]?\s*)?(?P<nick>[^:]{1,32}?)\s*:\s*(?P<text>.*)$",
    # Строки с этими словами — системные (не сообщения игроков).
    "system_phrases": ["присоединился", "присоединилась", "покинул", "покинула", "вышел из игры",
                       "вышла из игры", "отключился", "отключилась", "приєднався", "вийшов",
                       "joined the game", "has joined", "has left", "left the game", "disconnected"],
}

# Языки распознавания RapidOCR. Названия — в файлах языков интерфейса: ocr_lang.<код>.
OCR_LANGS = ["cyrillic", "ch", "korean"]


def ocr_lang_name(code):
    return t("ocr_lang." + (code if code in OCR_LANGS else "cyrillic"))

# Латинские буквы, похожие на русские: OCR иногда путает их в надписи «ОТКРЫТЬ ЧАТ».
LOOKALIKE = str.maketrans("ABCEHKMOPTXY", "АВСЕНКМОРТХУ")

SEEN_SECONDS = 30   # строку, которую не видно столько секунд, забываем
IMAGE_CACHE = 32           # сколько уже распознанных картинок помнить
ENGINE_RETRY = 30          # через сколько секунд снова пробовать запустить распознавание
LOWER_AFTER = 5     # одинаковых строк стало меньше: верим этому через столько секунд
                    # (OCR иногда на миг теряет строку — её возврат не должен давать повтор)


def settings_with_defaults(settings):
    result = dict(DEFAULTS)
    result.update(settings or {})
    return result


class ScreenSource:
    def __init__(self, settings, grab=None, is_paused=None):
        """settings: раздел "screen" из профиля игры.
        grab(): функция, возвращающая снимок экрана (для проверки без игры).
        is_paused(): True, пока окно игры свёрнуто (снимков не делаем)."""
        self.s = settings_with_defaults(settings.get("screen", settings))
        self.grab = grab or self.grab_screen
        self.is_paused = is_paused or (lambda: False)
        self.found = queue.Queue()     # новые сообщения из потока распознавания
        self.thread = None
        self.force = threading.Event()  # «прочитать один раз» (клавиша)
        self.stopped = threading.Event()
        self.chat_found = False
        self.image_cache = OrderedDict()   # отпечаток картинки -> разбор строк
        self.ocr_runs = 0              # сколько раз реально запускали распознавание
        self.engine = None
        self.connected = False
        self.status = t("screen.starting")
        self.anchor = None             # (лево, верх, право, низ) надписи на снимке
        self.anchor_thumb = None
        self.next_anchor_search = 0
        self.next_anchor_check = 0
        self.thumbs = {}               # область -> уменьшенная копия с прошлого раза
        self.last_ocr = {}             # область -> время последнего распознавания
        self.visible = {}              # область -> строки, распознанные последними
        # нормализованная строка -> {"count": сколько раз видна на экране,
        #                            "time": когда видели, "low_since": когда стало меньше}
        self.seen = {}
        # Битый шаблон строки не должен ронять запуск: берём стандартный и говорим об этом.
        self.pattern_error = None
        try:
            self.pattern = re.compile(self.s["line_pattern"])
        except (re.error, TypeError) as error:
            self.pattern_error = str(error)
            self.pattern = re.compile(DEFAULTS["line_pattern"])
        self.system = [p.lower() for p in self.s["system_phrases"]]
        self.url = t("screen.name")             # для строки состояния в окне
        self.engine_retry_at = 0       # когда снова пробовать запустить распознавание после ошибки

    # ---------- снимок экрана ----------

    def grab_screen(self):
        import mss
        with mss.mss() as screen:
            monitors = screen.monitors
            monitor = monitors[self.s["monitor"]] if self.s["monitor"] < len(monitors) else monitors[1]
            shot = screen.grab(monitor)
            return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    # ---------- главный метод (как у других источников) ----------

    def read_new(self):
        """Новые сообщения: [{"nick", "text", "enemy", "mode"}]. Не ждёт: распознавание
        идёт в своём потоке, здесь забираем то, что он уже нашёл."""
        if self.thread is None:
            self.thread = threading.Thread(target=self.loop, daemon=True)
            self.thread.start()
        messages = []
        while not self.found.empty():
            messages.extend(self.found.get())
        return messages

    def read_once(self):
        """Клавиша «Прочитать чат один раз»: один снимок сейчас же."""
        self.force.set()

    def stop(self):
        self.stopped.set()
        self.force.set()

    def loop(self):
        """Поток распознавания: пониженный приоритет, чтобы окно и перевод не тормозили."""
        try:
            ctypes.windll.kernel32.SetThreadPriority(ctypes.windll.kernel32.GetCurrentThread(), -1)
        except Exception:
            pass                                         # не Windows — работаем как есть
        while not self.stopped.is_set():
            if self.s["read_mode"] == "hotkey":
                if self.engine is None and time.time() >= self.engine_retry_at:
                    self.load_engine()
                    if self.engine is not None:
                        self.status = t("screen.hotkey_only")
                self.force.wait(0.5)
            else:
                interval = self.s["poll_seconds"] if self.chat_found else self.s["poll_idle_seconds"]
                self.force.wait(interval)
            if self.stopped.is_set():
                break
            forced = self.force.is_set()
            self.force.clear()
            if self.s["read_mode"] == "hotkey" and not forced:
                continue
            if not forced and self.is_paused():
                self.status = t("screen.paused")
                continue
            try:
                messages = self.poll(forced)
            except Exception as error:                   # поток не должен умирать
                self.status = t("screen.ocr_error", error=error)
                continue
            if messages:
                self.found.put(messages)

    def load_engine(self):
        """Запускает распознавание. При ошибке следующая попытка через ENGINE_RETRY секунд,
        а не на каждом снимке (иначе движок перегружается каждые полсекунды)."""
        try:
            self.engine = ocr_engines.RapidOcrEngine(self.s["ocr_lang"], threads=self.s["threads"])
            self.engine.load()
        except Exception as error:
            self.engine = None
            self.connected = False
            self.engine_retry_at = time.time() + ENGINE_RETRY
            self.status = t("screen.engine_error", error=error)

    def poll(self, forced=False):
        """Один снимок: новые сообщения. forced — по клавише (без проверки «изменилось ли»)."""
        if self.engine is None:
            if time.time() < self.engine_retry_at:
                return []
            self.load_engine()
            if self.engine is None:
                return []

        try:
            screen = self.grab()
        except Exception as error:
            self.connected = False
            self.status = t("screen.grab_error", error=error)
            return []

        boxes = self.chat_boxes(screen)
        self.chat_found = bool(boxes)
        if not boxes:
            self.connected = False
            if self.s["use_anchor"]:
                self.status = t("screen.looking", anchor=self.s["anchor_text"])
            else:
                self.status = t("screen.set_region")
            return []
        self.connected = True
        self.status = t("screen.found")

        now = time.time()
        for key, box in boxes.items():
            area = screen.crop(box)
            changed = self.changed(key, area)
            if forced or (changed and now - self.last_ocr.get(key, 0) >= self.s["min_ocr_seconds"]):
                self.last_ocr[key] = now
                self.visible[key] = self.recognize(area)
        return self.new_messages([self.visible.get(key, []) for key in boxes], now)

    def describe(self):
        if self.pattern_error:
            return self.status + " · " + t("screen.bad_pattern", error=self.pattern_error)
        return self.status

    # ---------- где чат ----------

    def chat_boxes(self, screen):
        """Области чата на снимке: {имя: (лево, верх, право, низ)} в пикселях."""
        width, height = screen.size
        boxes = {}
        for number, region in enumerate(self.s["regions"]):
            left, top, right, bottom = region["box"]
            box = (int(left * width), int(top * height), int(right * width), int(bottom * height))
            if box[2] - box[0] >= 2 and box[3] - box[1] >= 2:      # пустую область пропускаем
                boxes[t("screen.region", name=region.get("name", str(number + 1)))] = box

        if self.s["use_anchor"]:
            self.update_anchor(screen)
            if self.anchor:
                left, top, right, bottom = self.anchor
                chat_top = max(0, int(top - self.s["chat_height"] * height))
                chat_left = max(0, int(left - 0.04 * width))   # строки чата начинаются левее текста надписи (значок ↵)
                boxes[t("screen.above_anchor")] = (chat_left, chat_top,
                                         min(width, int(chat_left + self.s["chat_width"] * width)),
                                         max(chat_top + 1, int(top - 2)))
        return boxes

    def update_anchor(self, screen):
        """Находит надпись «ОТКРЫТЬ ЧАТ» и время от времени проверяет, что она на месте."""
        now = time.time()
        if self.anchor and now >= self.next_anchor_check:
            self.next_anchor_check = now + 2
            thumb = thumbnail(screen.crop(self.anchor))
            if difference(thumb, self.anchor_thumb) > 25:
                self.anchor = None       # надпись пропала или сдвинулась: ищем заново
        if self.anchor is None and now >= self.next_anchor_search:
            self.next_anchor_search = now + 3
            self.anchor = self.find_anchor(screen)
            if self.anchor:
                self.anchor_thumb = thumbnail(screen.crop(self.anchor))
                self.next_anchor_check = now + 2

    def find_anchor(self, screen):
        width, height = screen.size
        wanted = normalize_anchor(self.s["anchor_text"])
        for area in self.s["anchor_areas"]:
            left, top = int(area[0] * width), int(area[1] * height)
            part = screen.crop((left, top, int(area[2] * width), int(area[3] * height)))
            for x1, y1, x2, y2, text in self.engine.read_boxes(part):
                found = normalize_anchor(text)
                if wanted in found or difflib.SequenceMatcher(None, found, wanted).ratio() >= 0.75:
                    return (int(left + x1), int(top + y1), int(left + x2), int(top + y2))
        return None

    # ---------- распознавание ----------

    def changed(self, key, area):
        thumb = thumbnail(area)
        old = self.thumbs.get(key)
        self.thumbs[key] = thumb
        return old is None or difference(thumb, old) > self.s["change_threshold"]

    def recognize(self, area):
        """Область -> список сообщений, сверху вниз."""
        messages = []
        for row in self.analyze(area):
            if row["kind"] == "message":
                messages.append({"nick": row["nick"], "text": row["message"], "enemy": False, "mode": ""})
            elif row["kind"] == "continuation":
                messages[-1]["text"] += " " + row["text"]      # продолжение длинного сообщения
        return [m for m in messages if m["text"]]

    def analyze(self, area):
        """Разбор области по строкам (и для кнопки «Проверить область»):
        [{"text", "box", "score", "kind", "nick", "message"}], kind:
          message      — сообщение игрока (nick, message);
          continuation — продолжение прошлого сообщения;
          system       — системная строка («игрок вышел»), пропущена;
          time         — только время или цифры, пропущена;
          anchor       — сама надпись «ОТКРЫТЬ ЧАТ», пропущена;
          orphan       — строка без ника, и приклеить её не к чему, пропущена.
        Ту же картинку второй раз не распознаём: берём разбор из памяти."""
        fingerprint = hashlib.md5(area.tobytes()).hexdigest() + str(area.size)
        if fingerprint in self.image_cache:
            self.image_cache.move_to_end(fingerprint)
            return self.image_cache[fingerprint]
        rows = self.read_rows(area)
        self.ocr_runs += 1
        wanted = normalize_anchor(self.s["anchor_text"])
        result = []
        last = False                                     # есть ли сообщение, к которому клеить
        for text, box, score in rows:
            row = {"text": text, "box": box, "score": score, "nick": None, "message": None}
            if difflib.SequenceMatcher(None, normalize_anchor(text), wanted).ratio() >= 0.75:
                row["kind"] = "anchor"
            elif self.is_system(text):
                row["kind"], last = "system", False      # к системной строке ничего не клеим
            else:
                nick, message = split_nick(text, self.pattern)
                if nick:
                    row.update(kind="message", nick=nick, message=message)
                    last = True
                elif only_numbers(text):
                    row["kind"], last = "time", False    # строка из одного времени
                elif last:
                    row["kind"] = "continuation"
                else:
                    row["kind"] = "orphan"
            result.append(row)
        self.image_cache[fingerprint] = result
        while len(self.image_cache) > IMAGE_CACHE:
            self.image_cache.popitem(last=False)
        return result

    def read_rows(self, area):
        """Распознаёт область: [(текст строки, (л, в, п, н) в пикселях области, уверенность)].
        Серый цвет и контраст, увеличение; строки с низкой уверенностью — ещё раз крупнее."""
        scale = self.s["scale"]
        prepared = prepare(area) if self.s["contrast"] else area
        big = prepared.resize((max(1, int(area.width * scale)), max(1, int(area.height * scale))),
                              Image.LANCZOS)
        scored = getattr(self.engine, "read_scored", None)
        boxes = scored(big) if scored else [b + (1.0,) for b in self.engine.read_boxes(big)]
        if scored:
            boxes = [self.reread(big, box) if box[5] < self.s["reread_below"] else box for box in boxes]
        rows = []
        for text, (x1, y1, x2, y2), score in merge_rows_full(boxes):
            rows.append((text, (float(x1) / scale, float(y1) / scale, float(x2) / scale, float(y2) / scale),
                         float(score)))
        return rows

    def reread(self, image, box):
        """Перечитывает одну неуверенную строку, увеличив её ещё в 2 раза."""
        x1, y1, x2, y2, text, score = box
        pad = max(4, int((y2 - y1) * 0.3))
        left, top = max(0, int(x1) - pad), max(0, int(y1) - pad)
        right, bottom = min(image.width, int(x2) + pad), min(image.height, int(y2) + pad)
        if right - left < 2 or bottom - top < 2:
            return box                     # пустой кусок: перечитывать нечего
        part = image.crop((left, top, right, bottom))
        part = part.resize((part.width * 2, part.height * 2), Image.LANCZOS)
        try:
            again = self.engine.read_scored(part)
        except Exception:
            return box
        if not again:
            return box
        best_text = " ".join(t for *_, t, _ in sorted(again, key=lambda b: b[0]))
        best_score = min(s for *_, s in again)
        return (x1, y1, x2, y2, best_text, best_score) if best_score > score else box

    def is_system(self, text):
        lower = text.lower()
        return any(phrase in lower for phrase in self.system)

    # ---------- без повторов ----------

    def new_messages(self, lists, now):
        """lists: сообщения каждой области сверху вниз. Возвращает только новые.
        Считаем, сколько раз каждая строка видна сейчас (в разных областях берём
        наибольшее число): стало больше, чем было, — значит, появилась новая."""
        keys = [[self.canonical(normalize_line(m["nick"] + ":" + m["text"])) for m in messages]
                for messages in lists]
        counts = Counter()
        for region in keys:
            for key, number in Counter(region).items():
                counts[key] = max(counts[key], number)

        result, emitted = [], Counter()
        for messages, region in zip(lists, keys):
            for message, key in zip(messages, region):
                before = self.seen.get(key, {}).get("count", 0)
                if emitted[key] < counts[key] - before:
                    emitted[key] += 1
                    result.append(message)

        for key in set(counts) | set(self.seen):
            number = counts.get(key, 0)
            entry = self.seen.get(key)
            if entry is None:
                self.seen[key] = {"count": number, "time": now, "low_since": None}
                continue
            if number >= entry["count"]:
                entry.update(count=number, low_since=None)
            elif entry["low_since"] is None:
                entry["low_since"] = now
            elif now - entry["low_since"] >= LOWER_AFTER:
                entry.update(count=number, low_since=None)
            if number:
                entry["time"] = now
        for key in [k for k, e in self.seen.items() if now - e["time"] > SEEN_SECONDS]:
            del self.seen[key]
        return result

    def canonical(self, key):
        """Похожая строка, которую уже видели (OCR мог прочитать её чуть иначе)."""
        if key in self.seen:
            return key
        for old in self.seen:
            if difflib.SequenceMatcher(None, old, key).ratio() >= 0.85:
                return old
        return key


# ---------- маленькие помощники ----------

def thumbnail(image):
    """Уменьшенная серая копия для быстрого сравнения."""
    small = image.convert("L")
    small.thumbnail((240, 240))
    return small


def difference(a, b):
    """Насколько две уменьшенные копии отличаются (0 = одинаковые)."""
    if a is None or b is None or a.size != b.size:
        return 999
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]


def prepare(image):
    """Серый цвет с усилением контраста (ники разных цветов читаются одинаково)."""
    return ImageOps.autocontrast(image.convert("L"), cutoff=1).convert("RGB")


def merge_rows_full(boxes):
    """Как merge_rows, но с рамкой строки и уверенностью:
    [(текст, (л, в, п, н), наименьшая уверенность кусочков)]."""
    rows = []
    for box in sorted(boxes, key=lambda b: (b[1] + b[3]) / 2):
        x1, y1, x2, y2, text = box[:5]
        score = box[5] if len(box) > 5 else 1.0
        center, height = (y1 + y2) / 2, y2 - y1
        if rows and abs(rows[-1]["center"] - center) < height * 0.5:
            row = rows[-1]
            row["parts"].append((x1, text))
            row["box"] = (min(row["box"][0], x1), min(row["box"][1], y1),
                          max(row["box"][2], x2), max(row["box"][3], y2))
            row["score"] = min(row["score"], score)
        else:
            rows.append({"center": center, "parts": [(x1, text)], "box": (x1, y1, x2, y2), "score": score})
    return [(" ".join(t for _, t in sorted(row["parts"])).strip(), row["box"], row["score"]) for row in rows]


def merge_rows(boxes):
    """Склеивает кусочки текста, стоящие на одной строке, слева направо."""
    rows = []
    for x1, y1, x2, y2, text in sorted(boxes, key=lambda b: (b[1] + b[3]) / 2):
        center, height = (y1 + y2) / 2, y2 - y1
        if rows and abs(rows[-1]["center"] - center) < height * 0.5:
            rows[-1]["parts"].append((x1, text))
        else:
            rows.append({"center": center, "parts": [(x1, text)]})
    return [" ".join(t for _, t in sorted(row["parts"])).strip() for row in rows]


def split_nick(text, pattern=None):
    """'[12:34] Ivan: привет' -> ('Ivan', 'привет'). Без ника -> (None, текст).
    pattern: шаблон с группами nick и text (из профиля)."""
    pattern = pattern or re.compile(DEFAULTS["line_pattern"])
    found = pattern.match(text)
    if not found:
        return None, text
    nick = found.group("nick").strip()
    if not nick or len(nick) > 32 or nick.count(" ") > 2 or only_numbers(nick):
        return None, text           # «ник» из одних цифр или времени («12:34») — это не ник
    return nick, found.group("text").strip()


def only_numbers(text):
    """'12', '12:34', '[12:34]' -> True: цифры, время и знаки без букв."""
    return bool(re.fullmatch(r"[\d\s:.,\-\[\]()]+", text))


def normalize_anchor(text):
    return re.sub(r"\s+", "", text.upper().translate(LOOKALIKE))


def normalize_line(text):
    return re.sub(r"[\W_]+", "", text.lower())
