# Какие игры запущены и свёрнуто ли окно игры.
#
# Используется только список процессов Windows (как в Диспетчере задач) и список
# окон. В игру программа не лезет: ни память, ни файлы игры не читаются.

import ctypes
from ctypes import wintypes

kernel32 = ctypes.windll.kernel32
user32 = ctypes.windll.user32

TH32CS_SNAPPROCESS = 0x2
INVALID_HANDLE = ctypes.c_void_p(-1).value


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]


def running():
    """{имя exe в нижнем регистре: [id процессов]} — все запущенные программы."""
    result = {}
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == INVALID_HANDLE:
        return result
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            result.setdefault(entry.szExeFile.lower(), []).append(entry.th32ProcessID)
            ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return result


def running_games(games, processes=None):
    """games: {игра: имя процесса}. Возвращает множество запущенных игр."""
    processes = running() if processes is None else processes
    return {game for game, exe in games.items() if exe and exe.lower() in processes}


def is_minimized(exe, processes=None):
    """True, если у процесса exe есть видимые окна и все они свёрнуты.
    Процесс не запущен или окон нет -> False (не мешаем чтению экрана)."""
    processes = running() if processes is None else processes
    ids = set(processes.get(exe.lower(), [])) if exe else set()
    if not ids:
        return False
    states = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in ids and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):
            states.append(bool(user32.IsIconic(hwnd)))     # 4 = GW_OWNER: только главные окна
        return True

    user32.EnumWindows(each, 0)
    return bool(states) and all(states)


class GameWatcher:
    """Решает, на какую игру переключиться. Правила (просьба игрока):
       - переключаемся, только когда игра запустилась (её не было — появилась);
       - игра закрылась — профиль не меняем;
       - запущены две игры сразу — ничего не переключаем."""

    def __init__(self, games, processes=None):
        self.games = games                       # {игра: имя процесса}
        self.before = running_games(games, processes)

    def check(self, current, processes=None):
        """Возвращает игру, на которую надо переключиться, или None."""
        now = running_games(self.games, processes)
        started = now - self.before
        self.before = now
        if len(now) != 1 or not started:
            return None                          # ничего нового, или игр две и больше
        game = next(iter(now))
        return game if game != current else None

    def at_start(self, current, processes=None):
        """При запуске программы: если запущена ровно одна известная игра — она."""
        now = running_games(self.games, processes)
        if len(now) == 1:
            game = next(iter(now))
            return game if game != current else None
        return None
