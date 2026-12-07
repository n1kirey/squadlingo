# OCR-движки для чтения чата с экрана (этап 5).
#
# Каждый движок умеет одно: принять картинку и вернуть строки текста.
#   RapidOCR    — работает на процессоре, модели PP-OCRv5 (pip install rapidocr onnxruntime);
#   EasyOCR     — работает на видеокарте через torch (pip install easyocr, нужен torchvision);
#   Windows OCR — встроен в Windows, вызывается через PowerShell (windows_ocr.ps1).
#
# Некоторые движки не умеют все языки сразу, поэтому у одного движка
# может быть несколько вариантов («наборов языков»).

import json
import os
import subprocess
import sys
import tempfile

import paths
from ui import t

NO_WINDOW = 0x08000000   # не показывать чёрное окно PowerShell


def as_array(image):
    """Картинка PIL -> массив numpy. numpy загружается только здесь: в лёгкой сборке
    (без OCR) его нет, и программа без него запускается."""
    import numpy as np
    return np.array(image.convert("RGB"))


class EngineMissing(Exception):
    """Движок не установлен или не запускается."""


class RapidOcrEngine:
    """RapidOCR. lang: 'ch' (китайский, японский, английский), 'cyrillic', 'korean'."""

    LABELS = {"ch": "китайский, японский, английский", "cyrillic": "русский, английский",
              "korean": "корейский, английский"}

    def __init__(self, lang, threads=None):
        """threads: сколько ядер процессора можно занять (None — сколько захочет)."""
        self.lang = lang
        self.threads = threads
        self.name = f"RapidOCR ({self.LABELS[lang]})"
        self.device = "процессор"
        self.engine = None

    def load(self):
        if paths.flavor() == "lite":
            # Лёгкая сборка: распознавания экрана в ней нет совсем.
            raise EngineMissing(t("ocr.lite"))
        try:
            from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR
        except ImportError as error:
            raise EngineMissing(t("ocr.not_installed", command="python -m pip install rapidocr onnxruntime")) from error
        params = {
            "Rec.lang_type": LangRec(self.lang),
            "Rec.ocr_version": OCRVersion.PPOCRV5,
            "Rec.model_type": ModelType.MOBILE,
            "Global.log_level": "error",
            # Только процессор: видеокарта остаётся игре.
            "EngineConfig.onnxruntime.use_cuda": False,
            "EngineConfig.onnxruntime.use_dml": False,
        }
        if self.threads:
            params["EngineConfig.onnxruntime.intra_op_num_threads"] = int(self.threads)
            params["EngineConfig.onnxruntime.inter_op_num_threads"] = 1
        self.engine = RapidOCR(params=params)

    def read(self, image):
        """image: картинка PIL. Возвращает список строк."""
        result = self.engine(as_array(image))
        return list(result.txts or [])

    def read_boxes(self, image):
        """Как read, но со строками и их местом: [(лево, верх, право, низ, текст), ...]."""
        return [box[:5] for box in self.read_scored(image)]

    def read_scored(self, image):
        """Строки с местом и уверенностью: [(лево, верх, право, низ, текст, 0..1), ...]."""
        result = self.engine(as_array(image))
        lines = []
        if result.boxes is None:
            return lines
        scores = list(result.scores) if result.scores is not None else [1.0] * len(result.txts)
        for box, text, score in zip(result.boxes, result.txts, scores):
            xs = [point[0] for point in box]
            ys = [point[1] for point in box]
            lines.append((min(xs), min(ys), max(xs), max(ys), text, float(score)))
        return lines


class EasyOcrEngine:
    """EasyOCR. Китайский, японский и корейский он умеет только по одному, в паре с английским."""

    LABELS = {"ru": "русский", "ch_sim": "китайский", "ja": "японский", "ko": "корейский"}

    def __init__(self, langs):
        self.langs = langs
        self.name = "EasyOCR (" + ", ".join(self.LABELS.get(l, "английский") for l in langs) + ")"
        self.device = "?"
        self.reader = None

    def load(self):
        try:
            import torch
            import easyocr
        except ImportError as error:
            raise EngineMissing(t("ocr.cant_start", error=error)) from error
        gpu = torch.cuda.is_available()
        self.device = "видеокарта" if gpu else "процессор"
        self.reader = easyocr.Reader(self.langs, gpu=gpu, verbose=False)

    def read(self, image):
        return list(self.reader.readtext(as_array(image), detail=0))


class WindowsOcrBatch:
    """Windows OCR. Запускается одним вызовом PowerShell на все картинки,
    время каждого распознавания меряет сам скрипт windows_ocr.ps1."""

    def __init__(self, language):
        self.language = language
        self.name = "Windows OCR (" + {"ru": "русский", "en-US": "английский"}.get(language, language) + ")"
        self.device = "процессор"

    def read_many(self, images, repeats=3):
        """images: список картинок PIL. Возвращает список (строки, [время в мс], ошибка)."""
        folder = tempfile.mkdtemp(prefix="ocr_")
        files = []
        for number, image in enumerate(images):
            path = os.path.join(folder, f"{number}.png")
            image.convert("RGB").save(path)
            files.append(path)
        list_file = os.path.join(folder, "list.txt")
        with open(list_file, "w", encoding="utf-8") as file:
            file.write("\n".join(files))

        answer = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             paths.bundled("windows_ocr.ps1"), "-Language", self.language,
             "-Repeats", str(repeats), "-ListFile", list_file],
            capture_output=True, timeout=600, creationflags=NO_WINDOW)
        try:
            data = json.loads(answer.stdout.decode("utf-8"))
        except ValueError:
            raise EngineMissing(t("web.unclear", name="PowerShell") + ": " +
                                answer.stderr.decode("cp866", errors="replace")[:200])
        if isinstance(data, dict):
            data = [data]
        if len(data) == 1 and not data[0].get("file"):
            raise EngineMissing(data[0].get("error") or t("ocr.error"))

        results = []
        for item in data:
            lines = [line for line in (item.get("text") or "").split("\n") if line.strip()]
            results.append((lines, list(item.get("times_ms") or []), item.get("error") or ""))
        for path in files:
            os.remove(path)
        os.remove(list_file)
        os.rmdir(folder)
        return results


def all_engines():
    """Все варианты движков для сравнения."""
    python = [RapidOcrEngine("ch"), RapidOcrEngine("cyrillic"), RapidOcrEngine("korean")]
    if not getattr(sys, "frozen", False):
        # В собранную программу EasyOCR не входит (с torch программа весила бы гигабайты).
        python += [EasyOcrEngine(["ru", "en"]), EasyOcrEngine(["ch_sim", "en"]),
                   EasyOcrEngine(["ja", "en"]), EasyOcrEngine(["ko", "en"])]
    return {
        "python": python,
        "windows": [WindowsOcrBatch("ru"), WindowsOcrBatch("en-US")],
    }
