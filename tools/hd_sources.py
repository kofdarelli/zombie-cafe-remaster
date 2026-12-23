"""HD art, step 0: the pictures this game puts on the graphics card, as PNG, for the framework's HD pipeline.

    python tools/hd_sources.py

Reads original/unpacked/assets (never writes there). Writes build/hd/src/<name>.png (exact pixels: sheets kept as .cct.mid
are zlib-packed 4-bit pictures, the others are the PNGs themselves, lettering is white with its alpha),
hd_overrides/frames.json (where each separate drawing of a sheet is, so neighbours are enlarged apart from each other)
and build/hd/sources.json (sizes and keys, for runtime/host/hd_pack.py).
Which file each texture comes from was found by dumping every texture (--dump-textures) and comparing pixels.
"""
import json
import os
import struct
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'runtime', 'host'))
from hd_pack import tex_key  # noqa: E402

A = os.path.join(HERE, 'original', 'unpacked', 'assets')
CCT = 'characterParts characterParts2 furniture furniture2 furniture3 mapTiles recipeImages recipeImages2'.split()
PNG = ('dialogImages zombieChef2 zcImages ipad_CookBookUiImages iphone4_loadingEmpty iphone4_loadingFill menuImages '
       'ipad_ZukanUiImages loading Default-72A menuTitleImages cafeUiImages ingameUiImages').split()
FONTS = [f'thunder_{n}pt_0' for n in (12, 14, 16, 20, 24, 28, 36)]


def pow2(n):
    return 1 << (n - 1).bit_length()


def frames(a):
    """The separate drawings of a sheet: connected shapes, joined where their rectangles overlap."""
    n, _, s, _ = cv2.connectedComponentsWithStats((a > 0).astype(np.uint8), connectivity=8)
    r = [[int(x), int(y), int(x + w), int(y + h)] for x, y, w, h, _ in s[1:n]]
    while True:
        out, grid, joined = [], {}, False
        for b in sorted(r):
            cells = [(i, j) for i in range(b[0] // 64, b[2] // 64 + 1) for j in range(b[1] // 64, b[3] // 64 + 1)]
            hit = next((k for c in cells for k in grid.get(c, ()) if out[k][0] < b[2] and b[0] < out[k][2] and out[k][1] < b[3] and b[1] < out[k][3]), None)
            if hit is None:
                hit = len(out)
                out.append(b)
            else:
                o, joined = out[hit], True
                out[hit] = [min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3])]
            o = out[hit]
            for i in range(o[0] // 64, o[2] // 64 + 1):
                for j in range(o[1] // 64, o[3] // 64 + 1):
                    grid.setdefault((i, j), set()).add(hit)
        r = out
        if not joined:
            return [[x, y, x2 - x, y2 - y] for x, y, x2, y2 in sorted(r, key=lambda b: (b[1], b[0]))]


def one(name):
    if name in CCT:
        b = open(os.path.join(A, 'images', name + '.cct.mid'), 'rb').read()
        w, h = struct.unpack('<2I', b[8:16])
        raw = np.frombuffer(zlib.decompress(b[28:]), np.uint8)[:w * h * 2].reshape(h, w * 2)
        v = raw.view('<u2')
        im = np.stack([(v >> s & 15) * 17 for s in (12, 8, 4, 0)], -1).astype(np.uint8)
    elif name in FONTS:
        raw = np.array(Image.open(os.path.join(A, 'fonts', name + '.png')).convert('RGB'))[..., 0].copy()   # white on black
        im = np.dstack([np.full(raw.shape + (3,), 255, np.uint8), raw])
    else:
        png = Image.open(os.path.join(A, 'images', name + '.png'))
        im = np.array(png.convert('RGBA'))
        raw = np.ascontiguousarray(im[..., :3] if png.mode == 'RGB' else im).reshape(im.shape[0], -1)     # uploaded without alpha
    h, w = im.shape[:2]
    Image.fromarray(im).save(os.path.join(HERE, 'build', 'hd', 'src', name + '.png'), compress_level=3)
    fr = frames(im[..., 3]) if (im[..., 3] == 0).mean() > .02 else None
    return dict(name=name, tw=pow2(w), th=pow2(h), w=w, h=h, key=tex_key(raw), scale=4 if name in FONTS or max(w, h) <= 512 else 2), fr


def main():
    os.makedirs(os.path.join(HERE, 'build', 'hd', 'src'), exist_ok=True)
    names = CCT + PNG + FONTS
    with ProcessPoolExecutor(6) as ex:
        res = list(ex.map(one, names))
    json.dump([t for t, _ in res], open(os.path.join(HERE, 'build', 'hd', 'sources.json'), 'w'), indent=1)
    os.makedirs(os.path.join(HERE, 'hd_overrides'), exist_ok=True)
    json.dump({t['name']: f for t, f in res if f}, open(os.path.join(HERE, 'hd_overrides', 'frames.json'), 'w'), separators=(',', ':'))
    for t, f in res:
        print(f"{t['name']}: {t['w']}x{t['h']} in {t['tw']}x{t['th']}, key {t['key']}, {len(f) if f else 1} drawings, largest "
              f"{max((x[2] * x[3] for x in f), default=0) if f else t['w'] * t['h']} px")


if __name__ == '__main__':
    main()
