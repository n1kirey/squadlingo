# Рисует значок программы app.ico (запускать один раз: python make_icon.py).
# Тёмный скруглённый квадрат, на нём голубой пузырёк чата с тремя точками.

from PIL import Image, ImageDraw

BIG = 1024                      # рисуем крупно, потом уменьшаем — края получаются гладкими
BG = (27, 31, 38, 255)          # тёмный квадрат
EDGE = (52, 58, 68, 255)        # тонкая светлая кромка
BLUE = (91, 156, 245, 255)      # #5b9cf5
DOT = (20, 22, 26, 255)


def draw():
    image = Image.new("RGBA", (BIG, BIG), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((24, 24, BIG - 24, BIG - 24), radius=220, fill=EDGE)
    d.rounded_rectangle((40, 40, BIG - 40, BIG - 40), radius=206, fill=BG)
    # Пузырёк: скруглённый прямоугольник и хвостик слева снизу.
    d.rounded_rectangle((210, 250, 814, 690), radius=150, fill=BLUE)
    d.polygon([(300, 640), (270, 820), (470, 680)], fill=BLUE)
    # Три точки «печатает».
    for x in (370, 512, 654):
        d.ellipse((x - 52, 470 - 52, x + 52, 470 + 52), fill=DOT)
    return image


if __name__ == "__main__":
    picture = draw()
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    picture.resize((256, 256), Image.LANCZOS).save("app.ico", sizes=[(s, s) for s in sizes])
    picture.resize((256, 256), Image.LANCZOS).save("app.png")
    print("app.ico готов")
