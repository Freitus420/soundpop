"""Gera assets/icon.ico e assets/icon.png do SoundPop."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)

SIZE = 1024


def lerp_color(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def make_gradient(size, top_left, bottom_right):
    image = Image.new("RGB", (size, size))
    pixels = image.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / float(2 * size - 2)
            pixels[x, y] = lerp_color(top_left, bottom_right, t)
    return image


def rounded_mask(size, radius):
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def main():
    base = make_gradient(SIZE, (98, 214, 255), (0, 104, 196)).convert("RGBA")
    mask = rounded_mask(SIZE, 225)
    icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    icon.paste(base, (0, 0), mask)

    draw = ImageDraw.Draw(icon, "RGBA")

    # brilho diagonal no topo
    gloss = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(gloss)
    gdraw.ellipse((-200, -420, SIZE + 200, 430), fill=(255, 255, 255, 70))
    gloss.putalpha(Image.composite(gloss.getchannel("A"), Image.new("L", (SIZE, SIZE), 0), mask))
    icon.alpha_composite(gloss)

    center = SIZE // 2
    ring_r = 318
    ring_w = 46
    draw.ellipse(
        (center - ring_r, center - ring_r, center + ring_r, center + ring_r),
        outline=(255, 255, 255, 245),
        width=ring_w,
    )

    # anel externo suave
    draw.ellipse(
        (center - ring_r - 56, center - ring_r - 56, center + ring_r + 56, center + ring_r + 56),
        outline=(255, 255, 255, 70),
        width=16,
    )

    bars = [0.34, 0.56, 0.80, 0.62, 0.42]
    bar_w = 58
    gap = 34
    total = len(bars) * bar_w + (len(bars) - 1) * gap
    start_x = center - total // 2
    max_h = 330
    for i, factor in enumerate(bars):
        h = int(max_h * factor)
        x0 = start_x + i * (bar_w + gap)
        y0 = center - h // 2
        draw.rounded_rectangle(
            (x0, y0, x0 + bar_w, y0 + h),
            radius=bar_w // 2,
            fill=(255, 255, 255, 242),
        )

    # sombra interna sutil na base
    shadow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    sdraw.ellipse((0, SIZE * 0.62, SIZE, SIZE * 1.35), fill=(0, 40, 90, 70))
    shadow = shadow.filter(ImageFilter.GaussianBlur(60))
    shadow.putalpha(Image.composite(shadow.getchannel("A"), Image.new("L", (SIZE, SIZE), 0), mask))
    icon.alpha_composite(shadow)

    # redesenha os elementos da frente por cima da sombra
    draw = ImageDraw.Draw(icon, "RGBA")
    draw.ellipse(
        (center - ring_r, center - ring_r, center + ring_r, center + ring_r),
        outline=(255, 255, 255, 250),
        width=ring_w,
    )
    for i, factor in enumerate(bars):
        h = int(max_h * factor)
        x0 = start_x + i * (bar_w + gap)
        y0 = center - h // 2
        draw.rounded_rectangle(
            (x0, y0, x0 + bar_w, y0 + h),
            radius=bar_w // 2,
            fill=(255, 255, 255, 250),
        )

    # aplica a mascara arredondada final
    final = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    final.paste(icon, (0, 0), mask)

    png = final.resize((256, 256), Image.LANCZOS)
    png.save(ASSETS / "icon.png")

    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    final.resize((256, 256), Image.LANCZOS).save(
        ASSETS / "icon.ico",
        format="ICO",
        sizes=sizes,
    )
    print("gerado:", ASSETS / "icon.ico", "e", ASSETS / "icon.png")


if __name__ == "__main__":
    main()
