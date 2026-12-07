# Запуск всех проверок без игры: python tests\run_all.py  (или check.bat).
#
# Каждый файл test_*.py содержит функции test_*. Функция прошла, если не упала.
# Если упала — показываем причину. Если проверке чего-то не хватает (нет интернета,
# нет скриншотов), она пишет «пропущено» и причину.
#
# Ваши настоящие настройки не трогаются: на время проверки программа пишет
# свои файлы (кэш, словари) во временную папку.

import importlib
import os
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = os.path.dirname(HERE)
if not os.path.exists(os.path.join(SOURCES, "main.py")):
    # Копия tests в корне версии (Beta\b0.N\tests): код лежит в «Исходники».
    SOURCES = os.path.join(SOURCES, "Исходники")
sys.path.insert(0, SOURCES)
sys.path.insert(0, HERE)

# Временная папка вместо %APPDATA%\<APP_NAME> — до импорта модулей программы.
import paths  # noqa: E402
paths.DATA = tempfile.mkdtemp(prefix="app_tests_")
paths.APPDATA = paths.DATA                  # перенос старой папки настроек — тоже только во временной
paths.PROFILES = os.path.join(paths.DATA, "profiles")
paths.LOGS = os.path.join(paths.DATA, "logs")
paths.RESULTS = os.path.join(paths.DATA, "results")
paths.SETTINGS = os.path.join(paths.DATA, "settings.json")      # настоящий settings.json не трогаем
paths.BACKUP_B04 = os.path.join(paths.DATA, "backup_b0.4")
import translators  # noqa: E402
translators.CACHE_PATH = os.path.join(paths.DATA, "cache.json")
# Старые проверки написаны для русского интерфейса; проверки языков сами переключают язык.
import ui  # noqa: E402
ui.set_language("ru")

import helpers  # noqa: E402


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(f"Проверки {paths.APP_NAME} {paths.VERSION} (без игры)\n")
    passed = failed = skipped = 0
    files = sorted(f[:-3] for f in os.listdir(HERE) if f.startswith("test_") and f.endswith(".py"))
    for name in files:
        module = importlib.import_module(name)
        print(f"== {(module.__doc__ or name).strip().splitlines()[0]}")
        tests = [n for n in dir(module) if n.startswith("test_")]
        tests.sort(key=lambda n: getattr(module, n).__code__.co_firstlineno)  # по порядку в файле
        for test_name in tests:
            test = getattr(module, test_name)
            title = (test.__doc__ or test_name).strip().splitlines()[0]
            start = time.perf_counter()
            try:
                test()
                passed += 1
                print(f"   прошло       {title}  ({(time.perf_counter() - start) * 1000:.0f} мс)")
            except helpers.Skip as reason:
                skipped += 1
                print(f"   пропущено    {title}\n                причина: {reason}")
            except AssertionError as reason:
                failed += 1
                print(f"   НЕ ПРОШЛО    {title}\n                причина: {reason}")
            except Exception:
                failed += 1
                print(f"   НЕ ПРОШЛО    {title}\n                ошибка программы:")
                print("                " + traceback.format_exc().strip().replace("\n", "\n                "))
        print()
    print(f"Итого: прошло {passed}, не прошло {failed}, пропущено {skipped}.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
