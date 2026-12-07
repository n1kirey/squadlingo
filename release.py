# Релиз: собирает обе сборки, упаковывает zip для игроков и считает SHA-256.
# Запуск: pack.bat (или python release.py). Нужен pyinstaller.
#
# Что получается (папка release рядом с папкой исходников):
#   <APP_NAME>-<версия>-full.zip  — полная сборка (с распознаванием экрана);
#   <APP_NAME>-<версия>-lite.zip  — лёгкая сборка (без распознавания экрана);
#   SHA256SUMS.txt                — контрольные суммы обоих zip.
# В zip только то, что нужно игроку: папка программы, README, лицензии, история версий.
# Тестов, bat-файлов для разработчика и исходников в zip нет (они в репозитории).

import hashlib
import os
import subprocess
import sys
import zipfile

import paths

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.dirname(HERE)                      # сборки кладутся рядом с исходниками
OUT = os.path.join(DIST, "release")
FLAVORS = ["full", "lite"]
# Документы, которые кладутся в zip рядом с папкой программы.
DOCS = ["README.md", "README.ru.md", "LICENSE", "THIRD_PARTY_LICENSES.md", "CHANGELOG.md"]
# Чего в zip быть не должно ни при каких условиях (проверяется и тестом).
FORBIDDEN = ["tests/", "check.bat", "CLAUDE.md", "RELEASE_CONTENTS.md", "__pycache__",
             "compare_ocr", "compare_translators", "windows_ocr.ps1", "keys.json", "settings.json"]


def folder_name(flavor):
    return paths.APP_NAME if flavor == "full" else paths.APP_NAME + "-" + flavor


def zip_name(flavor):
    return f"{paths.APP_NAME}-{paths.VERSION}-{flavor}.zip"


def work_dir(flavor):
    """Временная папка PyInstaller для одной сборки."""
    return os.path.join(os.environ.get("TEMP", DIST), f"{paths.APP_NAME.lower()}_build_{flavor}")


def analysis_dir(flavor):
    """Где PyInstaller оставляет список того, что вошло в сборку (читает licenses.py)."""
    return os.path.join(work_dir(flavor), "app")


def build(flavor):
    """Сборка PyInstaller одной из двух версий в папку DIST/<имя>."""
    env = dict(os.environ, **{paths.env("FLAVOR"): flavor})
    work = work_dir(flavor)
    subprocess.run([sys.executable, "-m", "PyInstaller", "app.spec", "--noconfirm", "--clean",
                    "--distpath", DIST, "--workpath", work], cwd=HERE, env=env, check=True)


def members(flavor, dist=DIST, docs_folder=HERE):
    """Список (путь на диске, путь в zip) для одной сборки."""
    root = folder_name(flavor)
    found = []
    base = os.path.join(dist, root)
    for folder, _, names in os.walk(base):
        for name in names:
            path = os.path.join(folder, name)
            inside = os.path.relpath(path, dist).replace(os.sep, "/")
            found.append((path, inside))
    for name in DOCS:
        path = os.path.join(docs_folder, name)
        if os.path.exists(path):
            found.append((path, f"{root}/{name}"))
    return sorted(found, key=lambda item: item[1])


def forbidden(inside):
    """Служебный файл, которому не место в zip для игроков?"""
    lower = inside.lower()
    if lower.endswith((".py", ".bat")) and "/_internal/" not in lower:
        return True                   # наши исходники и bat-файлы (внутри библиотек PyInstaller .py бывают)
    return any(mark.lower() in lower for mark in FORBIDDEN)


def make_zip(flavor, dist=DIST, out=OUT, docs_folder=HERE):
    os.makedirs(out, exist_ok=True)
    target = os.path.join(out, zip_name(flavor))
    items = members(flavor, dist, docs_folder)
    bad = [inside for _, inside in items if forbidden(inside)]
    if bad:
        raise RuntimeError("в zip попало служебное: " + ", ".join(bad[:5]))
    if not any(inside.endswith(f"/{paths.APP_NAME}.exe") for _, inside in items):
        raise RuntimeError(f"нет сборки {folder_name(flavor)}: сначала соберите программу")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path, inside in items:
            archive.write(path, inside)
    return target


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_sums(files, out=OUT):
    """SHA256SUMS.txt в привычном виде: «сумма *имя_файла». Проверка в PowerShell:
    Get-FileHash <файл> -Algorithm SHA256."""
    path = os.path.join(out, "SHA256SUMS.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        for name in files:
            file.write(f"{sha256(name)} *{os.path.basename(name)}\n")
    return path


def main():
    if "--build-only" in sys.argv:              # build.bat: только одна сборка, без zip
        flavor = sys.argv[-1] if sys.argv[-1] in FLAVORS else "full"
        build(flavor)
        print("Готово:", os.path.join(DIST, folder_name(flavor), paths.APP_NAME + ".exe"))
        return
    skip_build = "--no-build" in sys.argv
    zips = []
    for flavor in FLAVORS:
        if not skip_build:
            print(f"== сборка {flavor}")
            build(flavor)
        zips.append(make_zip(flavor))
        print("   ", zips[-1], f"{os.path.getsize(zips[-1]) // (1024 * 1024)} МБ")
    print("   ", write_sums(zips))


if __name__ == "__main__":
    main()
