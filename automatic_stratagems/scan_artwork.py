"""Compose button badges and cooldown layers."""
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont


@lru_cache(maxsize=128)
def badged_icon(path, generation=None):
    with Image.open(path) as source:
        image = source.convert('RGBA')
    return badge(image)


def badge(image):
    size = min(image.size)
    diameter = round(size * .25)
    margin = max(1, round(size * .02))
    left, top = image.width - diameter - margin, margin
    draw = ImageDraw.Draw(image)
    draw.ellipse((left, top, left + diameter, top + diameter), fill='#ffbf36',
                 outline='#171717', width=max(1, round(size * .012)))
    font = ImageFont.load_default(size=round(diameter * .8))
    draw.text((left + diameter / 2, top + diameter / 2), '?', font=font,
              fill='#171717', anchor='mm')
    return image


@lru_cache(maxsize=128)
def hud_layers(root, generation, ready, disabled, size):
    def load(path):
        with Image.open(root / path) as source:
            return source.convert('RGBA').resize(size, Image.Resampling.LANCZOS)

    color = load(ready)
    # Offline catalogs from earlier versions have only transparent artwork.
    if disabled:
        gray = load(disabled)
    else:
        gray = color.convert('L').point(lambda v: 26 + v * .5).convert('RGBA')
        gray.putalpha(color.getchannel('A'))
    return color, gray


@lru_cache(maxsize=32)
def interference(size, frame):
    # Reuse eight noise textures across the whole deck.
    return Image.effect_noise(size, 95).convert('RGBA')


def hud_icon(view, key, size, level=None, count=None, effect=None):
    color, gray = hud_layers(view.root, view.catalog_stamp or view.generation, *view.artwork[key], tuple(size))
    result = (color if level is None else gray).copy()
    edge = min(result.height - 1, round(result.height * (level or 0) / 100))
    if edge:
        result.paste(color.crop((0, 0, result.width, edge)), (0, 0))
        result.paste('white', (0, edge, result.width, edge + 1))
    if effect == 'AA':
        result = color.copy()
        band = round(result.height * .17)
        mid = result.height // 2
        result.paste('#b41120', (0, mid - band, result.width, mid + band))
    elif effect is not None:
        result = Image.blend(gray, interference(result.size, effect), .76)
    if count:
        draw = ImageDraw.Draw(result)
        side = round(min(size) * .29)
        draw.rectangle((0, 0, side - 1, side - 1), fill='black')
        draw.text((side / 2, side / 2), str(count), anchor='mm', fill='white',
                  font=ImageFont.load_default(size=max(1, round(side * .85))))
    return result
