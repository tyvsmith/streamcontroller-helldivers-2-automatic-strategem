"""Classify button artwork with Pillow's 0..255 HSV hue scale and draw badges."""
from collections import Counter
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

@lru_cache(maxsize=512)
def icon_color(path, generation=None):
    with Image.open(path) as source:
        image = source.convert('RGBA')
        hsv = image.convert('RGB').convert('HSV')
        counts = Counter()
        for (h, s, v), (_, _, _, alpha) in zip(hsv.getdata(), image.getdata()):
            if alpha < 128 or s < 60 or v < 90:
                continue
            # UI filter "blue" includes cyan artwork; recognition names its
            # calibrated OpenCV hue family "cyan".
            color = ('red' if h < 31 or h >= 234 else 'yellow' if h < 54
                     else 'green' if h < 110 else 'blue' if h < 200 else None)
            if color:
                counts[color] += 1
    return counts.most_common(1)[0][0] if counts else None


def catalog_colors(root, keys, generation=None):
    colors = {}
    for key in keys:
        try:
            colors[key] = icon_color(str(Path(root) / 'icons' / (key + '.png')), generation)
        except OSError:
            colors[key] = None
    return colors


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


# Opaque equivalents of the translucent HUD panels on a dark background.
HUD = {
    'offensive': ('#ffa385', '#53393f', 'B', 91),
    'supply': ('#8dffff', '#2e505b', 'R', 87),
    'defensive': ('#b9ff85', '#576753', 'B', 80),
    'mission': ('#ffffac', '#5c5d42', 'B', 104),
}


@lru_cache(maxsize=128)
def hud_layers(path, generation, category, size):
    border, background, channel, tint = HUD.get(category, HUD['mission'])
    with Image.open(path) as source:
        # Recover the tint/cream blend from the catalog's highest-contrast channel.
        source = source.convert('RGBA')
        icon = ImageOps.colorize(source.getchannel(channel), border, 'white',
                                 blackpoint=tint, whitepoint=247 if channel == 'R' else 217)
        icon.putalpha(source.getchannel('A'))
        icon = icon.resize(size, Image.Resampling.LANCZOS)
    color = Image.new('RGBA', size, background)
    color.alpha_composite(icon)
    draw = ImageDraw.Draw(color)
    w, h = size
    stroke = max(1, round(min(size) * 5 / 86))
    if Path(path).stem.startswith('Bomber'):
        # Buzzard call-ins have a dotted frame.
        for i in range(9):
            x, y = round(i * (w - stroke) / 8), round(i * (h - stroke) / 8)
            for left, top in ((0, y), (w-stroke, y), (x, 0), (x, h-stroke)):
                color.paste(border, (left, top, left+stroke, top+stroke))
    else:
        draw.rectangle((0, 0, w-1, h-1), outline=border, width=stroke)
    gray = color.convert('L').point(lambda v: 26 + v * .50).convert('RGBA')
    return color, gray


def hud_icon(view, key, size, level=None):
    path = str(view.root / 'icons' / f'{key}.png')
    color, gray = hud_layers(path, view.generation, view.categories.get(key), tuple(size))
    if level is None:
        return color.copy()
    result = gray.copy()
    edge = min(result.height - 1, round(result.height * level / 100))
    if edge:
        result.paste(color.crop((0, 0, result.width, edge)), (0, 0))
        result.paste('white', (0, edge, result.width, edge + 1))
    return result
