# Снимки всех окон программы на каждом языке интерфейса -> tests\screens_ui\<язык>_<номер>.png
#
# Окна на несколько секунд появляются на экране, поэтому:
#   - запускайте, когда игра НЕ запущена (скрипт сам проверяет и откажется);
#   - во время снимков не трогайте мышь и клавиатуру.
# Настоящие настройки игрока не трогаются: всё во временной папке, как у проверок.

import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))       # папка с кодом программы (до helpers: он берёт paths)

import paths  # noqa: E402
paths.DATA = tempfile.mkdtemp(prefix="app_tests_")
paths.APPDATA = paths.DATA                  # перенос старой папки настроек — тоже только во временной
paths.PROFILES = os.path.join(paths.DATA, "profiles")
paths.LOGS = os.path.join(paths.DATA, "logs")
paths.RESULTS = os.path.join(paths.DATA, "results")
paths.SETTINGS = os.path.join(paths.DATA, "settings.json")
paths.BACKUP_B04 = os.path.join(paths.DATA, "backup_b0.4")

OUT = os.path.join(HERE, "screens_ui")
GAMES = ["aces.exe", "helldivers2.exe"]


def running_games():
    """Запущенные игры (только список процессов Windows, в игру не заглядываем)."""
    try:
        answer = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, timeout=20,
                                creationflags=0x08000000)
        names = answer.stdout.decode("cp866", errors="replace").lower()
    except Exception:
        return ["(не удалось проверить список процессов)"]
    return [game for game in GAMES if f'"{game}"' in names]


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    games = running_games()
    if games:
        print("Игра запущена (" + ", ".join(games) + "): снимки не делаю, чтобы окна не появились поверх игры.")
        print("Закройте игру и запустите screenshots.bat ещё раз.")
        return 1

    # Как в программе: чёткий текст при масштабе экрана больше 100%, и координаты окон
    # совпадают с пикселями снимка.
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    from PIL import ImageGrab
    import main as program
    import test_9c_b08 as checks
    import ui

    os.makedirs(OUT, exist_ok=True)
    paths.prepare()
    program.load_settings = lambda: {}
    for code in checks.BUILT_IN:
        number = [0]

        def shoot(window):
            window.deiconify()
            window.attributes("-topmost", True)
            window.lift()
            window.update()
            time.sleep(0.4)
            window.update()
            x, y = window.winfo_rootx(), window.winfo_rooty()
            box = (x, y, x + window.winfo_width(), y + window.winfo_height())
            number[0] += 1
            name = os.path.join(OUT, f"{code}_{number[0]:02d}.png")
            ImageGrab.grab(bbox=box, all_screens=True).save(name)
            print("   ", os.path.basename(name), "—", window.title())

        print(f"== {code}")
        checks.ON_WINDOW = shoot
        with checks.hidden_windows(hidden=False), checks.language(code):
            checks.build_all_windows([])
    print("\nГотово:", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
