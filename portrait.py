"""Regenerate the ASCII portrait on the left of dark_mode.svg / light_mode.svg from ACYok.jpg."""
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
PHOTO = ROOT / 'ACYok.jpg'
SVG_NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', SVG_NS)

RAMP = "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. "
# Ink coverage of each ramp glyph in one monospace cell, measured with Consolas and
# DejaVu Sans Mono so the tone mapping holds for whichever font the viewer has.
COVERAGE = np.array([
    0.1820, 0.2359, 0.2028, 0.1670, 0.1933, 0.2000, 0.2000, 0.2042, 0.1827, 0.0772,
    0.1389, 0.1475, 0.1488, 0.1466, 0.1674, 0.1684, 0.1666, 0.1674, 0.1494, 0.1675,
    0.1511, 0.1790, 0.1955, 0.2031, 0.1047, 0.1272, 0.1180, 0.1639, 0.1206, 0.1556,
    0.1136, 0.1003, 0.1072, 0.1262, 0.1261, 0.1163, 0.0886, 0.1248, 0.1237, 0.1180,
    0.0840, 0.0840, 0.0962, 0.0968, 0.0969, 0.1233, 0.1203, 0.1197, 0.1162, 0.1167,
    0.0948, 0.0250, 0.0511, 0.0859, 0.0542, 0.0818, 0.0817, 0.1114, 0.0706, 0.1096,
    0.1304, 0.0631, 0.0440, 0.0411, 0.0536, 0.0557, 0.0167, 0.0274, 0.0239, 0.0000,
])

# 38 columns stay left of the text column at x=390; 19 lines at 20px keep the square photo square.
COLS, ROWS = 38, 19
X, FIRST_Y, LINE_H = 15, 100, 20
GAMMA = 1.2
CLIP = (2, 98)


def render_rows(dense_for_bright):
    gray = Image.open(PHOTO).convert('L').resize((COLS, ROWS), Image.Resampling.LANCZOS)
    tones = np.asarray(gray, dtype=float)
    lo, hi = np.percentile(tones, CLIP)
    norm = np.clip((tones - lo) / (hi - lo), 0.0, 1.0)
    density = norm if dense_for_bright else 1.0 - norm
    target = density ** GAMMA * COVERAGE.max()
    idx = np.abs(COVERAGE - target[..., None]).argmin(axis=2)
    return [''.join(RAMP[i] for i in row) for row in idx]


def update_svg(path, rows):
    tree = ET.parse(path)
    root = tree.getroot()
    text_el = next(el for el in root.findall(f'{{{SVG_NS}}}text') if el.get('x') == str(X))
    text_el.set('y', str(FIRST_Y))
    for child in list(text_el):
        text_el.remove(child)
    text_el.text = '\n'
    for index, row in enumerate(rows):
        attrs = {'x': str(X), 'y': str(FIRST_Y + index * LINE_H)}
        el = ET.SubElement(text_el, f'{{{SVG_NS}}}tspan', attrs)
        el.text = row
        el.tail = '\n'
    tree.write(path, encoding='utf-8', xml_declaration=True)


def main():
    # Light theme draws dark ink on a light background, so dark pixels take dense glyphs;
    # dark theme draws light ink on a dark background, so bright pixels take dense glyphs.
    for name, dense_for_bright in (('light_mode.svg', False), ('dark_mode.svg', True)):
        path = ROOT / name
        update_svg(path, render_rows(dense_for_bright))
        print('updated', path)


if __name__ == '__main__':
    main()
