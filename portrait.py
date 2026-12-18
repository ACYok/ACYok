"""Regenerate the ASCII portrait on the left of dark_mode.svg / light_mode.svg from ACYok.jpg.

Requires Pillow, numpy and mediapipe (selfie segmentation removes the background)."""
import os

os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')

from pathlib import Path
import xml.etree.ElementTree as ET

import mediapipe as mp
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
PHOTO = ROOT / 'ACYok.jpg'
SVG_NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', SVG_NS)

RAMP = "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. "
# Ink coverage of each ramp glyph in one 8px monospace cell, measured with Consolas
# (109% size-adjust) and DejaVu Sans Mono so tone mapping holds for whichever font is used.
COVERAGE = np.array([
    0.1870, 0.2425, 0.2096, 0.1694, 0.2001, 0.2046, 0.2035, 0.2053, 0.1919, 0.0810,
    0.1419, 0.1526, 0.1516, 0.1502, 0.1712, 0.1718, 0.1704, 0.1711, 0.1513, 0.1689,
    0.1561, 0.1820, 0.2010, 0.2065, 0.1094, 0.1309, 0.1237, 0.1662, 0.1263, 0.1619,
    0.1180, 0.1040, 0.1103, 0.1290, 0.1289, 0.1202, 0.0916, 0.1333, 0.1285, 0.1229,
    0.0865, 0.0865, 0.0995, 0.1025, 0.1027, 0.1281, 0.1258, 0.1256, 0.1236, 0.1245,
    0.0991, 0.0264, 0.0533, 0.0892, 0.0545, 0.0843, 0.0842, 0.1161, 0.0733, 0.1129,
    0.1368, 0.0662, 0.0457, 0.0433, 0.0551, 0.0582, 0.0173, 0.0280, 0.0251, 0.0000,
])

# Head-and-shoulders crop (left, top, right, bottom) of ACYok.jpg.
CROP = (100, 0, 820, 720)
# At 8px Consolas with 109% size-adjust a glyph advances 4.794px: 76 columns span ~364px
# and stay left of the text column at x=390; 40 lines at 9px keep the square crop square.
COLS, ROWS = 76, 40
FONT_SIZE = 8
X, FIRST_Y, LINE_H = 15, 102, 9
CLIP = (2, 98)


def subject_mask(rgb):
    with mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=0) as segmenter:
        mask = segmenter.process(rgb).segmentation_mask.astype('float32')
    mask[mask < 0.05] = 0.0
    return mask


def render_rows(dense_for_bright):
    photo = Image.open(PHOTO).convert('RGB')
    left, top, right, bottom = CROP
    gray = np.asarray(photo.convert('L'), dtype='float32')[top:bottom, left:right]
    mask = subject_mask(np.asarray(photo))[top:bottom, left:right]
    # Per-cell person coverage and mask-weighted tone, so background pixels never bleed into the figure.
    alpha = np.asarray(Image.fromarray(mask).resize((COLS, ROWS), Image.Resampling.BOX), dtype=float)
    lit = np.asarray(Image.fromarray(gray * mask).resize((COLS, ROWS), Image.Resampling.BOX), dtype=float)
    tones = lit / np.maximum(alpha, 1e-6)
    lo, hi = np.percentile(tones[alpha > 0.5], CLIP)
    norm = np.clip((tones - lo) / (hi - lo), 0.0, 1.0)
    density = norm if dense_for_bright else 1.0 - norm
    target = alpha * density * COVERAGE.max()
    idx = np.abs(COVERAGE - target[..., None]).argmin(axis=2)
    return [''.join(RAMP[i] for i in row) for row in idx]


def update_svg(path, rows):
    tree = ET.parse(path)
    root = tree.getroot()
    text_el = next(el for el in root.findall(f'{{{SVG_NS}}}text') if el.get('x') == str(X))
    text_el.set('y', str(FIRST_Y))
    text_el.set('font-size', f'{FONT_SIZE}px')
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
