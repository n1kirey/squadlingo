# Журналы программы с ограничением размера (ротация).
#
# Когда файл журнала больше MAX_BYTES (2 МБ), он переименовывается в «имя.1»,
# прежний «имя.1» — в «имя.2» и так далее; храним KEEP (3) старые копии,
# более старая удаляется. Уже существующий большой журнал не удаляется:
# при первой ротации он просто становится «имя.1».

import os
import threading

MAX_BYTES = 2 * 1024 * 1024
KEEP = 3

_lock = threading.Lock()


def rotate(path, max_bytes=MAX_BYTES, keep=KEEP):
    """Если журнал больше max_bytes — сдвигает копии. True, если сдвинули."""
    try:
        if os.path.getsize(path) <= max_bytes:
            return False
    except OSError:
        return False                       # файла ещё нет
    try:
        oldest = f"{path}.{keep}"
        if os.path.exists(oldest):
            os.remove(oldest)
        for number in range(keep - 1, 0, -1):
            if os.path.exists(f"{path}.{number}"):
                os.replace(f"{path}.{number}", f"{path}.{number + 1}")
        os.replace(path, f"{path}.1")
        return True
    except OSError as error:               # файл занят другой программой — попробуем позже
        print("Не удалось сдвинуть журнал", path, error)
        return False


def append(path, text, max_bytes=MAX_BYTES, keep=KEEP):
    """Дописывает строку в журнал, сначала проверив размер."""
    with _lock:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        rotate(path, max_bytes, keep)
        with open(path, "a", encoding="utf-8") as file:
            file.write(text)


class RotatingLog:
    """Файл для sys.stdout/sys.stderr у собранной программы (paths.LOG_NAME) с ротацией.
    Размер проверяется не на каждой записи, а раз в CHECK_EVERY записей."""

    CHECK_EVERY = 200

    def __init__(self, path, max_bytes=MAX_BYTES, keep=KEEP):
        self.path, self.max_bytes, self.keep = path, max_bytes, keep
        self.writes = 0
        os.makedirs(os.path.dirname(path), exist_ok=True)
        rotate(path, max_bytes, keep)
        self.file = open(path, "a", encoding="utf-8", buffering=1)

    def write(self, text):
        with _lock:
            self.file.write(text)
            self.writes += 1
            if self.writes >= self.CHECK_EVERY:
                self.writes = 0
                self.file.flush()
                if os.path.getsize(self.path) > self.max_bytes:
                    self.file.close()
                    rotate(self.path, self.max_bytes, self.keep)
                    self.file = open(self.path, "a", encoding="utf-8", buffering=1)
        return len(text)

    def flush(self):
        with _lock:
            self.file.flush()

    def isatty(self):
        return False
