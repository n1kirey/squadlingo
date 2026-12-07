# Рисует синтетические эталонные кадры чата для проверки OCR -> tests\data\screens.
#
# Ники и фразы выдуманные, личных данных нет. Кадры похожи на чат Helldivers 2:
# тёмный фон с «интерфейсом», справа внизу строки «Ник: текст», под ними надпись
# «ОТКРЫТЬ ЧАТ». Что на каждом кадре должно распознаться — в screens\expected.json.
#
# Запуск (нужен только если меняете кадры): python tests\data\make_screens.py
# Шрифты берутся из Windows (Bahnschrift, Microsoft YaHei, Yu Gothic).

import json
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "screens")
FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
SIZE = (1920, 1080)

# Каждый кадр: имя, язык распознавания (как в профиле), строки чата.
FRAMES = [
    ("ru_en", "cyrillic", [("Vostok_77", "нужна помощь на точке B"),
                           ("ShieldWall", "on my way, 30 sec"),
                           ("Kotik_Pilot", "спасибо, отходим к эвакуации"),
                           ("RedComet", "gg wp")]),
    ("en", "cyrillic", [("BlueHarbor", "need ammo resupply"),
                        ("Nomad_Fox", "watch the left flank"),
                        ("QuietRiver", "extracting in 2 min")]),
    ("zh", "ch", [("LongWei", "我们去撤离点"),
                  ("XiaoMing88", "需要支援"),
                  ("ShieldWall", "ok coming")]),
    ("ja", "ch", [("Sakura_Ken", "ありがとう"),
                  ("Hikari22", "左に敵がいます"),
                  ("BlueHarbor", "nice shot")]),
]


def font(names, size):
    for name in names:
        path = os.path.join(FONTS, name)
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    raise SystemExit("нет шрифта: " + ", ".join(names))


def background(seed):
    """Тёмный фон с пятнами и линиями — чтобы OCR работал не на идеально чистой картинке."""
    rng = random.Random(seed)
    image = Image.new("RGB", SIZE, (14, 18, 26))
    draw = ImageDraw.Draw(image)
    for _ in range(40):
        x, y = rng.randrange(SIZE[0]), rng.randrange(SIZE[1])
        w, h = rng.randrange(60, 500), rng.randrange(40, 300)
        shade = rng.randrange(18, 60)
        draw.rectangle([x, y, x + w, y + h], fill=(shade, shade + 6, shade + 14))
    for _ in range(25):
        draw.line([rng.randrange(SIZE[0]), rng.randrange(SIZE[1]),
                   rng.randrange(SIZE[0]), rng.randrange(SIZE[1])], fill=(40, 52, 70), width=3)
    return image.filter(ImageFilter.GaussianBlur(3))


def draw_frame(name, lines, seed):
    image = background(seed)
    draw = ImageDraw.Draw(image, "RGBA")
    latin = font(["bahnschrift.ttf", "segoeui.ttf", "arial.ttf"], 26)
    cjk = font(["msyh.ttc", "YuGothM.ttc"], 26) if name == "zh" else font(["YuGothM.ttc", "msyh.ttc"], 26)
    anchor_font = font(["bahnschrift.ttf", "arial.ttf"], 30)
    left, bottom = int(SIZE[0] * 0.62), int(SIZE[1] * 0.86)
    # Надпись «ОТКРЫТЬ ЧАТ» в тёмной плашке, как в игре.
    draw.rectangle([left, bottom, left + 340, bottom + 50], fill=(8, 10, 14, 230), outline=(70, 70, 70))
    draw.text((left + 60, bottom + 8), "ОТКРЫТЬ ЧАТ", font=anchor_font, fill=(230, 230, 230))
    # Строки чата снизу вверх над надписью.
    y = bottom - 20 - 40 * len(lines)
    draw.rectangle([left - 10, y - 10, SIZE[0] - 10, bottom - 10], fill=(0, 0, 0, 120))
    for nick, text in lines:
        nick_text = nick + ":"
        draw.text((left, y), nick_text, font=latin, fill=(250, 214, 80))
        x = left + draw.textlength(nick_text + " ", font=latin)
        use = cjk if any(ord(c) > 0x2E80 for c in text) else latin
        draw.text((x, y), text, font=use, fill=(240, 240, 240))
        y += 40
    return image


def main():
    os.makedirs(OUT, exist_ok=True)
    expected = {}
    for number, (name, ocr_lang, lines) in enumerate(FRAMES):
        image = draw_frame(name, lines, seed=number + 1)
        file = f"chat_{name}.png"
        image.save(os.path.join(OUT, file), optimize=True)
        expected[file] = {"ocr_lang": ocr_lang,
                          "messages": [{"nick": nick, "text": text} for nick, text in lines]}
        print(file)
    with open(os.path.join(OUT, "expected.json"), "w", encoding="utf-8") as out:
        json.dump(expected, out, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
