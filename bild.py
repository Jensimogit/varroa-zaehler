"""Runs in a container without internet: strangers' photos in /in -> clean copies and marked copies in /out, result as JSON.

Only pixels are carried over: no EXIF, no GPS, no comments, no thumbnails."""
import json, os, sys
import onnxruntime, pillow_heif
from PIL import Image, ImageDraw, ImageOps
sys.path.insert(0, "/app")
from milben import count
pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = 60_000_000          # above twice of that Pillow refuses (bomb), between it is checked below
crops = json.loads(os.environ.get("CROPS", "{}"))
session = onnxruntime.InferenceSession("/app/varrodetector.onnx", providers=["CPUExecutionProvider"])
out = []
for name in sorted(os.listdir("/in")):
    n = os.path.splitext(name)[0]
    try:
        im = Image.open(f"/in/{name}", formats=["JPEG", "PNG", "HEIF"])
        if im.width * im.height > Image.MAX_IMAGE_PIXELS or min(im.size) < 800:
            raise ValueError("Größe")
        im = ImageOps.exif_transpose(im).convert("RGB")
    except Exception as e:                   # broken, no image, logo in a signature
        out.append({"foto": n, "fehler": type(e).__name__ if not isinstance(e, ValueError) else "zu klein, zu groß oder unlesbar"})
        continue
    im = Image.frombytes("RGB", im.size, im.tobytes())
    boxes, width = count(session, im)
    x1, y1, x2, y2 = (v * s for v, s in zip(crops.get(n, [0, 0, 1, 1]), (im.width, im.height) * 2))
    mine = [b for b in boxes if x1 <= (b[0] + b[2]) / 2 < x2 and y1 <= (b[1] + b[3]) / 2 < y2]
    im.save(f"/out/{n}_foto.jpg", quality=93)
    f = min(1, 3000 / max(im.size))
    small = im.resize((round(im.width * f), round(im.height * f)))
    d = ImageDraw.Draw(small)
    for b in mine:
        d.rectangle([b[0] * f - 3, b[1] * f - 3, b[2] * f + 3, b[3] * f + 3], outline=(0, 170, 0), width=2)
    if n in crops:
        d.rectangle([x1 * f, y1 * f, x2 * f - 1, y2 * f - 1], outline=(30, 90, 220), width=4)
    small.save(f"/out/{n}_milben.jpg", quality=88)
    out.append({"foto": n, "milben": len(mine), "milbe_breit": width and round(width), "pixel": list(im.size)})
json.dump(out, open("/out/ergebnis.json", "w"), ensure_ascii=False)
