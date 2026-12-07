# Как собирать программу (PyInstaller). Запускается из собрать.bat и упаковать.bat (release.py).
# Сборка «папкой»: <APP_NAME>.exe и рядом папка _internal с Python и библиотеками.
# Так программа запускается быстрее, чем один большой exe, и её реже
# принимают за вирус.
#
# Две сборки:
#   полная (по умолчанию)        — папка <APP_NAME>: всё, включая распознавание экрана (RapidOCR);
#   лёгкая (<APP_NAME>_FLAVOR=lite) — папка <APP_NAME>-lite: без распознавания экрана, в разы меньше.
#                                   Для War Thunder (локальный адрес игры) и лог-файлов.
# Служебное для разработчика (сравнение переводчиков и OCR) в сборки не входит.

import json
import os
import re
import sys

from PyInstaller.utils.hooks import collect_data_files

sys.path.insert(0, SPECPATH)
import paths  # noqa: E402  (название программы — только в paths.APP_NAME)

FLAVOR = os.environ.get(paths.env("FLAVOR"), "full")
NAME = paths.APP_NAME if FLAVOR == "full" else paths.APP_NAME + "-" + FLAVOR

# Пометка сборки: «Сообщить об ошибке» и сообщение «OCR только в полной сборке» берут её отсюда.
build_info = os.path.join(workpath, "build.json")
os.makedirs(workpath, exist_ok=True)
with open(build_info, "w", encoding="utf-8") as file:
    json.dump({"flavor": FLAVOR, "version": paths.VERSION}, file)

# Свойства exe (Проводник → Свойства → Подробно): ProductName и FileDescription = APP_NAME.
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct,  # noqa: E402
                                                 StringTable, VarFileInfo, VarStruct, VSVersionInfo)
numbers = tuple((list(map(int, re.findall(r"\d+", paths.VERSION))) + [0, 0, 0, 0])[:4])
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[StringFileInfo([StringTable("040904B0", [
        StringStruct("ProductName", paths.APP_NAME),
        StringStruct("FileDescription", f"{paths.APP_NAME} — {paths.APP_SUBTITLE}"),
        StringStruct("ProductVersion", paths.VERSION),
        StringStruct("FileVersion", paths.VERSION),
        StringStruct("OriginalFilename", paths.APP_NAME + ".exe"),
        StringStruct("InternalName", paths.APP_NAME),
        StringStruct("LegalCopyright", "MIT License"),
    ])]), VarFileInfo([VarStruct("Translation", [0x0409, 1200])])])
version_file = os.path.join(workpath, "version_info.txt")
with open(version_file, "w", encoding="utf-8") as file:
    file.write(str(version_info))

datas = [
    ("profiles", "profiles"),            # профили игр по умолчанию
    ("lang", "lang"),                    # языки интерфейса ui_*.json
    ("app.ico", "."),                    # значок окон и панели задач
    ("app.png", "."),                    # значок в полосе заголовка
    (build_info, "."),                   # какая это сборка
]
# Служебные модули разработчика и всё, что не нужно игроку.
# bidi (python-bidi, LGPL) RapidOCR подключает только для письма справа налево — не берём.
excludes = ["compare_ocr", "compare_translators", "bidi", "torch", "torchvision", "easyocr", "matplotlib",
            "scipy", "pandas", "IPython", "notebook", "pytest", "openvino", "paddle", "tensorrt"]
hiddenimports = []
if FLAVOR == "full":
    datas += collect_data_files("rapidocr")  # модели распознавания и их настройки
    from PyInstaller.utils.hooks import collect_submodules
    hiddenimports += collect_submodules("rapidocr")
else:
    excludes += ["rapidocr", "onnxruntime", "cv2", "numpy", "shapely", "pyclipper", "omegaconf"]

a = Analysis(
    ["main.py"],
    pathex=["."],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=paths.APP_NAME,
          console=False, upx=False, icon="app.ico", version=version_file)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)
