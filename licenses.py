# Собирает THIRD_PARTY_LICENSES.md: лицензии всего, что попадает в сборку.
#
# Список берётся из самой сборки PyInstaller (какие модули и файлы вошли),
# а сведения о лицензии — из метаданных установленных пакетов (importlib.metadata).
# Запуск после сборки: python licenses.py  (упаковать.bat делает это сам).
#
# То, чего нет среди пакетов Python (сам Python, Tcl/Tk, загрузчик PyInstaller,
# модели распознавания), описано вручную в EXTRA.

import ast
import importlib.metadata as metadata
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "THIRD_PARTY_LICENSES.md")

# Пакеты, нужные только для сборки, в программу не входят.
BUILD_ONLY = {"pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pefile", "pywin32-ctypes",
              "setuptools", "packaging", "pip"}

EXTRA = [
    ("Python", sys.version.split()[0], "PSF-2.0", "https://docs.python.org/3/license.html",
     "Интерпретатор Python и стандартная библиотека / Python interpreter and standard library."),
    ("Tcl/Tk", "", "Tcl/Tk License (BSD-style)", "https://www.tcl.tk/software/tcltk/license.html",
     "Окна программы (tkinter) / GUI toolkit used by tkinter."),
    ("PyInstaller bootloader", "", "GPL-2.0-or-later WITH Bootloader-exception",
     "https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt",
     "Загрузчик внутри .exe. Исключение для загрузчика разрешает распространять собранную программу "
     "под любой лицензией / The bootloader exception allows distributing the bundled app under any license."),
    ("PaddleOCR PP-OCRv5 models (via RapidOCR)", "", "Apache-2.0",
     "https://github.com/PaddlePaddle/PaddleOCR/blob/main/LICENSE",
     "Модели распознавания текста, только в полной сборке / Text recognition models, full build only."),
    ("Microsoft Visual C++ Runtime (VCRUNTIME140.dll)", "", "Microsoft Visual C++ Redistributable license",
     "https://visualstudio.microsoft.com/license-terms/",
     "Распространяемые библиотеки, поставляются вместе с Python / Redistributable runtime shipped with Python."),
]


def bundled_modules(work):
    """Верхние имена модулей, вошедших в сборку (из PYZ-00.toc и Analysis-00.toc)."""
    names = set()
    for toc in ("PYZ-00.toc", "Analysis-00.toc"):
        path = os.path.join(work, toc)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as file:
            text = file.read()
        try:
            data = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            continue
        for item in walk(data):
            if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[0], str):
                names.add(item[0].replace("\\", "/").split("/")[0].split(".")[0])
    return names


def walk(data):
    if isinstance(data, (list, tuple)):
        if isinstance(data, tuple) and len(data) in (2, 3) and all(isinstance(x, str) for x in data[:2]):
            yield data
        for part in data:
            yield from walk(part)


def distributions_for(modules):
    """{имя пакета: distribution} для модулей сборки."""
    mapping = metadata.packages_distributions()
    found = {}
    for module in modules:
        for name in mapping.get(module, []):
            if name.lower() in BUILD_ONLY:
                continue
            try:
                found[name] = metadata.distribution(name)
            except metadata.PackageNotFoundError:
                pass
    return found


def license_of(dist):
    meta = dist.metadata
    text = meta.get("License-Expression") or ""
    if not text:
        classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or []
                       if c.startswith("License ::")]
        text = ", ".join(c for c in classifiers if c != "OSI Approved")
    if not text:
        raw = (meta.get("License") or "").strip()
        text = raw.splitlines()[0][:80] if raw else "unknown"
    return text


def homepage(dist):
    meta = dist.metadata
    if meta.get("Home-page"):
        return meta["Home-page"]
    for entry in meta.get_all("Project-URL") or []:
        label, _, url = entry.partition(",")
        if label.strip().lower() in ("homepage", "home", "source", "repository", "source code"):
            return url.strip()
    return ""


def license_texts(dist):
    """Тексты файлов лицензии из пакета (LICENSE, COPYING, NOTICE…)."""
    texts = []
    for item in dist.files or []:
        name = os.path.basename(str(item)).upper()
        if ".DIST-INFO" in str(item).upper() and any(mark in name for mark in ("LICEN", "COPYING", "NOTICE")):
            try:
                texts.append((str(item), item.read_text(encoding="utf-8")))
            except (OSError, UnicodeDecodeError, AttributeError):
                pass
    return texts


def write(work_full, work_lite=None):
    full = distributions_for(bundled_modules(work_full))
    lite = distributions_for(bundled_modules(work_lite)) if work_lite else {}
    lines = ["# Third-party licenses / Лицензии сторонних компонентов", "",
             "The program itself is MIT-licensed (see LICENSE). The builds include the components below.",
             "Сама программа — под лицензией MIT (файл LICENSE). В сборки входят компоненты ниже.", "",
             "| Component | Version | License | Build | Link |", "|---|---|---|---|---|"]
    for name, version, license, url, _ in EXTRA:
        build = "full" if "PaddleOCR" in name else "full, lite"
        lines.append(f"| {name} | {version} | {license} | {build} | {url} |")
    for name in sorted(full, key=str.lower):
        dist = full[name]
        build = "full, lite" if name in lite else "full"
        lines.append(f"| {dist.metadata['Name']} | {dist.version} | {license_of(dist)} | {build} | {homepage(dist)} |")
    lines += ["", "## Notes / Пояснения", ""]
    for name, _, _, _, note in EXTRA:
        lines.append(f"- **{name}:** {note}")
    lines += ["", "## License texts / Тексты лицензий", ""]
    for name in sorted(full, key=str.lower):
        for path, text in license_texts(full[name]):
            lines += [f"### {full[name].metadata['Name']} ({os.path.basename(path)})", "", "```", text.strip(), "```", ""]
    with open(OUT, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")
    return full, lite


def main():
    import release
    full, lite = write(release.analysis_dir("full"), release.analysis_dir("lite"))
    for name in sorted(full, key=str.lower):
        print(f"{name:28} {license_of(full[name])}{'' if name in lite else '   (только полная)'}")
    print("->", OUT)


if __name__ == "__main__":
    main()
