# Список мониторов Windows (для вывода окна на второй монитор).

import ctypes
from ctypes import wintypes


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def list_monitors():
    """Возвращает [(x, y, ширина, высота, основной_ли), ...] рабочих областей мониторов."""
    result = []
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC,
                                       ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def callback(monitor, dc, rect, data):
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        ctypes.windll.user32.GetMonitorInfoW(monitor, ctypes.byref(info))
        work = info.rcWork
        result.append((work.left, work.top, work.right - work.left,
                       work.bottom - work.top, bool(info.dwFlags & 1)))
        return 1

    ctypes.windll.user32.EnumDisplayMonitors(None, None, callback_type(callback), 0)
    # Основной монитор первым, остальные слева направо.
    result.sort(key=lambda m: (not m[4], m[0], m[1]))
    return result
