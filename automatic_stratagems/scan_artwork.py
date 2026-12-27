"""Classify button artwork with Pillow's 0..255 HSV hue scale and draw badges."""
from collections import Counter
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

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


@lru_cache(maxsize=32)
def cooldown_layers(path, generation, stale, size):
    if stale:
        icon = badged_icon(path, generation)
    else:
        with Image.open(path) as source:
            icon = source.convert('RGBA')
    icon = icon.resize(size, Image.Resampling.LANCZOS)
    color = Image.new('RGBA', size, '#00475c')
    color.alpha_composite(icon)
    gray = Image.new('RGBA', size, '#292929')
    muted = icon.convert('L').point(lambda v: v * .58).convert('RGBA')
    muted.putalpha(icon.getchannel('A'))
    gray.alpha_composite(muted)
    return color, gray


def cooldown_icon(path, generation, stale, level, size):
    color, gray = cooldown_layers(path, generation, stale, size)
    result = gray.copy()
    edge = round(result.height * level / 100)
    if edge:
        result.paste(color.crop((0, 0, result.width, edge)), (0, 0))
    if 0 < level < 100:
        y = min(edge, result.height - 1)
        result.paste('white', (0, y, result.width, y + 1))
    return result
