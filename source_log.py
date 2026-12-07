# Модуль «Источник чата»: лог-файл.
#
# Некоторые игры (и программы-помощники) пишут чат в текстовый файл. Программа
# только читает этот файл: каждую новую строку разбирает на ник и текст
# по шаблону из профиля. В игру ничего не отправляется.
#
# Настройки в профиле игры, раздел source.log:
#   "path":     путь к файлу;
#   "encoding": кодировка (utf-8, cp1251, utf-16…);
#   "line_pattern":   шаблон строки с группами nick и text
#                     (по умолчанию как у экрана: «[12:34] Nick: текст»);
#   "system_phrases": строки с этими словами пропускаем.
#
# Читаем только строки, появившиеся после запуска программы (старый чат не
# показываем). Если файл начали писать заново, читаем с начала. «Заново» узнаём
# по трём признакам: файл стал короче, поменялось его начало (первые байты)
# или это другой файл с тем же именем (номер файла в Windows).

import codecs
import hashlib
import os
import re

import source_screen
from ui import t

DEFAULTS = {
    "path": "",
    "encoding": "utf-8",
    "line_pattern": source_screen.DEFAULTS["line_pattern"],
    "system_phrases": source_screen.DEFAULTS["system_phrases"],
}

ENCODINGS = ["utf-8", "utf-8-sig", "cp1251", "utf-16", "cp866", "latin-1"]
HEAD_BYTES = 256             # по стольким первым байтам узнаём, что файл переписан


def settings_with_defaults(settings):
    result = dict(DEFAULTS)
    result.update(settings or {})
    return result


def file_head(path):
    """Отпечаток первых байт файла."""
    with open(path, "rb") as file:
        return hashlib.md5(file.read(HEAD_BYTES)).hexdigest()


def file_id(path):
    """Номер файла (в Windows — индекс файла на диске): у нового файла он другой."""
    info = os.stat(path)
    return (info.st_dev, info.st_ino)


class LogFileSource:
    def __init__(self, settings):
        """settings: раздел source профиля (берём из него "log")."""
        self.s = settings_with_defaults(settings.get("log", settings))
        self.path = self.s["path"]
        # Битый шаблон строки не должен ронять чтение: берём стандартный и говорим об этом.
        self.pattern_error = None
        try:
            self.pattern = re.compile(self.s["line_pattern"])
        except (re.error, TypeError) as error:
            self.pattern_error = str(error)
            self.pattern = re.compile(DEFAULTS["line_pattern"])
        self.system = [p.lower() for p in self.s["system_phrases"]]
        self.position = None           # где остановились (в байтах); None — ещё не открывали
        self.decoder = None
        self.head = None               # отпечаток начала файла
        self.id = None                 # номер файла
        self.rest = ""                 # недописанная строка (без перевода строки)
        self.connected = False
        self.status = t("log.starting")
        self.url = self.path

    def describe(self):
        if self.pattern_error:
            return self.status + " · " + t("screen.bad_pattern", error=self.pattern_error)
        return self.status

    def make_decoder(self):
        """Декодер для чтения с середины файла. У utf-16 метка порядка байт (BOM) есть
        только в начале файла: читаем её оттуда, чтобы не потерять при чтении с середины."""
        encoding = self.s["encoding"]
        if encoding.lower().replace("_", "-") == "utf-16":
            try:
                with open(self.path, "rb") as file:
                    start = file.read(2)
            except OSError:
                start = b""
            encoding = "utf-16-be" if start == codecs.BOM_UTF16_BE else "utf-16-le"
        try:
            return codecs.getincrementaldecoder(encoding)(errors="replace")
        except LookupError:
            self.status = t("log.bad_encoding", encoding=encoding)
            return codecs.getincrementaldecoder("utf-8")(errors="replace")

    def start_at(self, position):
        """Начать читать с position (при первом открытии — с конца: старое пропускаем)."""
        self.position = position
        self.decoder = self.make_decoder()
        self.rest = ""

    def rewritten(self, size):
        """Файл начали писать заново?"""
        if size < self.position:
            return True
        try:
            if file_id(self.path) != self.id:
                return True
            return self.position >= HEAD_BYTES and file_head(self.path) != self.head
        except OSError:
            return False

    def read_new(self):
        if not self.path:
            self.connected = False
            self.status = t("log.no_path")
            return []
        try:
            size = os.path.getsize(self.path)
            if self.position is None:
                self.start_at(size)
            elif self.rewritten(size):
                self.start_at(0)           # файл начали писать заново: читаем с начала
            if self.position == 0 or self.head is None or self.id is None:
                self.head, self.id = file_head(self.path), file_id(self.path)
            self.connected = True
            self.status = t("log.reading", file=os.path.basename(self.path))
            if size == self.position:
                return []
            with open(self.path, "rb") as file:
                file.seek(self.position)
                data = file.read(size - self.position)
        except FileNotFoundError:
            self.connected = False
            self.status = t("log.missing", path=self.path)
            return []
        except OSError as error:            # файл занят, нет прав и т. п.
            self.connected = False
            self.status = t("log.cannot_open", path=self.path, error=error.strerror or error)
            return []
        if self.position < HEAD_BYTES <= self.position + len(data):
            self.head = file_head(self.path)   # начало файла дописалось: запоминаем заново
        self.position += len(data)
        text = self.rest + self.decoder.decode(data)
        text = text.lstrip("﻿")
        lines = text.splitlines(keepends=True)
        self.rest = ""
        if lines and not lines[-1].endswith(("\n", "\r")):
            self.rest = lines.pop()    # строку ещё дописывают — дочитаем в следующий раз
        return self.parse([line.strip("\r\n") for line in lines])

    def parse(self, lines):
        messages = []
        for line in lines:
            text = line.strip().lstrip("﻿")
            if not text or any(phrase in text.lower() for phrase in self.system):
                continue
            nick, message = source_screen.split_nick(text, self.pattern)
            if nick and message:
                messages.append({"nick": nick, "text": message, "enemy": False, "mode": ""})
        return messages
