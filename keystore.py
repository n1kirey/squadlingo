# Хранение ключей переводчиков (DeepL, Google Cloud, Microsoft, ИИ...).
#
# Ключи шифруются встроенной защитой Windows DPAPI (CryptProtectData): расшифровать
# их можно только под вашей учётной записью Windows на этом компьютере.
# Файл: %APPDATA%\<APP_NAME>\keys.json — внутри только зашифрованные данные.
# Ключи никогда не пишутся в журналы, кэш и на страницу телефона.

import base64
import ctypes
import json
import os
from ctypes import wintypes

import paths
from ui import t

# «Соль» для DPAPI — из первого названия программы, а не из APP_NAME. НЕ менять при переименовании:
# иначе ключи, сохранённые раньше, не расшифруются.
ENTROPY = (paths.FIRST_NAME + " chat translator").encode("ascii")


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


# Точные типы вызовов Windows: без них на 64-битной системе указатели могут обрезаться.
_crypt32 = ctypes.windll.crypt32
_kernel32 = ctypes.windll.kernel32
_PBLOB = ctypes.POINTER(DATA_BLOB)
_crypt32.CryptProtectData.argtypes = [_PBLOB, wintypes.LPCWSTR, _PBLOB, ctypes.c_void_p,
                                      ctypes.c_void_p, wintypes.DWORD, _PBLOB]
_crypt32.CryptProtectData.restype = wintypes.BOOL
_crypt32.CryptUnprotectData.argtypes = [_PBLOB, ctypes.POINTER(wintypes.LPWSTR), _PBLOB,
                                        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, _PBLOB]
_crypt32.CryptUnprotectData.restype = wintypes.BOOL
_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
_kernel32.LocalFree.restype = ctypes.c_void_p


def _blob(data):
    buffer = ctypes.create_string_buffer(data, len(data))
    return DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


def _bytes(blob):
    data = ctypes.string_at(blob.pbData, blob.cbData)
    _kernel32.LocalFree(ctypes.cast(blob.pbData, ctypes.c_void_p))
    return data


def protect(text):
    """Строка -> зашифрованная строка (base64)."""
    source, keep1 = _blob(text.encode("utf-8"))
    entropy, keep2 = _blob(ENTROPY)
    result = DATA_BLOB()
    if not _crypt32.CryptProtectData(ctypes.byref(source), paths.APP_NAME, ctypes.byref(entropy),
                                                  None, None, 0x1, ctypes.byref(result)):
        raise OSError(t("keys.encrypt_failed"))
    return base64.b64encode(_bytes(result)).decode("ascii")


def unprotect(encoded):
    """Зашифрованная строка -> исходная строка. Чужой или испорченный ключ -> ''."""
    try:
        source, keep1 = _blob(base64.b64decode(encoded))
    except (ValueError, TypeError):
        return ""
    entropy, keep2 = _blob(ENTROPY)
    result = DATA_BLOB()
    if not _crypt32.CryptUnprotectData(ctypes.byref(source), None, ctypes.byref(entropy),
                                                    None, None, 0x1, ctypes.byref(result)):
        return ""
    return _bytes(result).decode("utf-8")


def _path():
    return os.path.join(paths.DATA, "keys.json")


def _load_all():
    try:
        with open(_path(), encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def get(name):
    """Ключ переводчика name или ''."""
    encoded = _load_all().get(name)
    return unprotect(encoded) if encoded else ""


def put(name, key):
    """Сохраняет ключ (пустой ключ — удаляет)."""
    data = _load_all()
    if key:
        data[name] = protect(key)
    else:
        data.pop(name, None)
    os.makedirs(paths.DATA, exist_ok=True)
    # Атомарная запись: сначала временный файл, потом замена. Если программа упадёт
    # посреди записи, старый keys.json останется целым.
    temporary = _path() + ".tmp"
    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, _path())


def hide_in(text, keys):
    """Убирает ключи из текста (например, из сообщения об ошибке): заменяет на ***."""
    for key in keys:
        if key and len(key) >= 4:
            text = text.replace(key, "***")
    return text
