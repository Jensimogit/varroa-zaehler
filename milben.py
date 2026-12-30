"""Finds varroa mites on a photo of the bottom board: model of VarroDetector (YOLO v11 nano, AGPL-3.0,
https://github.com/jodivaso/varrodetector, v0.0.3) as ONNX, in overlapping tiles of the enlarged photo.

The original program looks at the whole photo in a fixed size and misses most mites that are small in the picture.
Here the photo is enlarged until a mite is about 45 pixels wide; then a photo from far and one from near agree."""
import numpy as np
from PIL import Image

TILE, LAP = 1536, 160


def nms(b, iou=0.5):
    keep, order = [], b[:, 4].argsort()[::-1]
    area = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    while order.size:
        i, rest = order[0], order[1:]
        keep.append(i)
        w = np.clip(np.minimum(b[i, 2], b[rest, 2]) - np.maximum(b[i, 0], b[rest, 0]), 0, None)
        h = np.clip(np.minimum(b[i, 3], b[rest, 3]) - np.maximum(b[i, 1], b[rest, 1]), 0, None)
        inter = w * h
        order = rest[inter / (area[i] + area[rest] - inter) <= iou]
    return b[keep]


def starts(size):
    return [0] if size <= TILE else sorted({min(x, size - TILE) for x in range(0, size, TILE - LAP)})


def detect(session, im, scale, conf=0.1):
    """boxes x1, y1, x2, y2, confidence in pixels of the photo"""
    W, H = round(im.width * scale), round(im.height * scale)
    big = im.resize((W, H), Image.BILINEAR)
    found, name = [], session.get_inputs()[0].name
    for y in starts(H):
        for x in starts(W):
            tile = np.full((TILE, TILE, 3), 114, np.uint8)
            part = np.asarray(big.crop((x, y, min(x + TILE, W), min(y + TILE, H))))
            tile[:part.shape[0], :part.shape[1]] = part
            p = session.run(None, {name: (tile.transpose(2, 0, 1)[None] / np.float32(255)).astype(np.float32)})[0][0].T
            p = p[p[:, 4] >= conf]
            if len(p):
                b = np.column_stack([p[:, 0] - p[:, 2] / 2, p[:, 1] - p[:, 3] / 2, p[:, 0] + p[:, 2] / 2, p[:, 1] + p[:, 3] / 2, p[:, 4]])
                # cut at an inner edge of the tile: the neighbour sees it whole
                e = 3
                ok = ((b[:, 0] > e) | (x == 0)) & ((b[:, 1] > e) | (y == 0)) & ((b[:, 2] < TILE - e) | (x + TILE >= W)) & ((b[:, 3] < TILE - e) | (y + TILE >= H))
                found.append(b[ok] + [x, y, x, y, 0])
    if not found:
        return np.zeros((0, 5))
    b = nms(np.concatenate(found))
    b[:, :4] /= scale
    return b


WIDTH, LIMIT = 45, 150e6                                    # wanted width of a mite; most pixels after enlarging


def count(session, im, conf=0.25):
    """boxes and the width of a mite in the photo (None if there are too few to tell)"""
    largest = min(4, (LIMIT / (im.width * im.height)) ** 0.5)
    scale, best, width = min(2, largest), np.zeros((0, 5)), None
    for _ in range(3):
        b = detect(session, im, scale, conf)
        if len(b) >= len(best):
            best = b
        if len(b) < 5:                                      # nothing there, or too small to be found: look closer once
            if scale >= min(3, largest):
                break
            scale = min(3, largest)
            continue
        width = float(np.median(np.maximum(b[:, 2] - b[:, 0], b[:, 3] - b[:, 1])))
        best, wanted = b, float(np.clip(WIDTH / width, 1, largest))
        if abs(wanted / scale - 1) < 0.15:
            break
        scale = wanted
    return best, width
