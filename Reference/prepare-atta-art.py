"""Prepare the flat Atta artwork used for the website pouch mockups.

usage: python Reference/prepare-atta-art.py

Reads (in Reference/):
  atta-1kg-artwork.webp        printer's 1 kg flat print file (untouched)
  atta-5kg-back-source.webp    the 5 kg back (real 5 kg company details, colour-matched to the printed pack)

Writes (in Reference/):
  atta-1kg-artwork-web.webp    1 kg artwork with the blank MRP / batch box filled in
  atta-5kg-artwork.webp        the same with the net-weight "1" changed to "5" (no 5 kg print file yet)
  atta-5kg-back-web.webp       5 kg back flattened to its two panels, blank barcode and MRP boxes filled in

The white boxes are left blank on the print files because the barcode sticker,
MRP, lot number and dates are added at packing time. On the website they read as
holes, so they are filled with the surrounding pack colour.
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda name: os.path.join(HERE, name)


def white_boxes(a, x0, y0, x1, y1, min_w=60, min_h=20):
    """Find solid white rectangles inside the search window."""
    w = a[y0:y1, x0:x1, :3].astype(int).min(-1) > 235
    rows = np.nonzero(w.sum(1) > min_w)[0]
    found, start, prev = [], None, None
    for y in list(rows) + [None]:
        if start is None:
            start = prev = y
            continue
        if y is None or y != prev + 1:
            if prev - start + 1 >= min_h:
                cols = np.nonzero(w[start:prev + 1].sum(0) > (prev - start) * 0.8)[0]
                found.append((x0 + cols.min(), y0 + start, x0 + cols.max(), y0 + prev))
            start = y
        prev = y
    return found


def fill_box(img, box, pad=4, margin=20, ring=40, sigma=14):
    """Paint out a white box (and its light, slightly warped rim) with the pack colour.

    The box rectangle plus every light pixel around it is masked. The masked area is
    filled with a smooth colour field estimated from the surrounding pack background
    (normalised Gaussian blur; text and other artwork are ignored).
    """
    a = np.asarray(img).astype(np.float32).copy()
    X0, Y0 = box[0] - margin - ring, box[1] - margin - ring
    X1, Y1 = box[2] + margin + ring, box[3] + margin + ring
    win = a[Y0:Y1, X0:X1, :3]
    h, w = win.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    bx0, by0, bx1, by1 = (box[0] - X0, box[1] - Y0, box[2] - X0, box[3] - Y0)
    rect = (xx >= bx0 - pad) & (xx <= bx1 + pad) & (yy >= by0 - pad) & (yy <= by1 + pad)
    # the rim leans out to the right; the labels sit just left and the 1 kg barcode digits
    # just above, so only look wide on the right
    near = (xx >= bx0 - pad - 2) & (xx <= bx1 + margin) & (yy >= by0 - pad - 2) & (yy <= by1 + pad + 2)
    light = (win.min(-1) > 105) & near
    light = np.asarray(Image.fromarray((light * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))) > 0
    mask = rect | light
    bg = (win[..., 0] > 215) & (win[..., 1] > 150) & (win[..., 1] < 225) & (win[..., 2] < 90) & ~mask

    def blur(arr):
        r = int(3 * sigma)
        k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2); k /= k.sum()
        out = np.apply_along_axis(lambda v: np.convolve(np.pad(v, r, mode="edge"), k, "valid"), 0, arr)
        return np.apply_along_axis(lambda v: np.convolve(np.pad(v, r, mode="edge"), k, "valid"), 1, out)

    wsum = blur(bg * 1.0)
    field = np.dstack([blur(win[..., c] * bg) for c in range(3)]) / np.maximum(wsum, 1e-3)[..., None]
    # second pass with a wider blur where the first had too little background nearby
    weak = wsum < 0.05
    if weak.any():
        sigma = sigma * 3
        wsum2 = blur(bg * 1.0)
        field2 = np.dstack([blur(win[..., c] * bg) for c in range(3)]) / np.maximum(wsum2, 1e-3)[..., None]
        field[weak] = field2[weak]
    # feather the mask edge by 1.5 px so there is no hard seam
    soft = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5))) / 255.0
    soft = np.maximum(soft, mask)[..., None]
    a[Y0:Y1, X0:X1, :3] = win * (1 - soft) + field * soft
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def one_to_five(img):
    """Change the net-weight "1" (x 605-619, y 852-873 in the print file) to "5"."""
    a = img.copy()
    arr = np.asarray(a).astype(int)
    x0, x1, y0, y1 = 605, 619, 852, 873
    box = arr[y0:y1 + 1, x0:x1 + 1]
    yel = (box[..., 0] > 200) & (box[..., 1] > 160) & (box[..., 2] < 130)
    red = tuple(int(v) for v in np.median(arr[860:875, 590:600].reshape(-1, 3), 0))
    yc = tuple(int(v) for v in np.median(box[yel].reshape(-1, 3), 0))
    ImageDraw.Draw(a).rectangle((x0 - 1, y0 - 1, x1 + 1, y1 + 1), fill=red)
    h = y1 - y0 + 1
    font_path = "C:/Windows/Fonts/arialbd.ttf"
    size = 10
    while True:
        bb = ImageFont.truetype(font_path, size + 1).getbbox("5")
        if bb[3] - bb[1] > h:
            break
        size += 1
    bb = ImageFont.truetype(font_path, size).getbbox("5")
    w = bb[2] - bb[0]
    S = 4
    big = Image.new("L", ((w + 4) * S, (h + 4) * S), 0)
    fb = ImageFont.truetype(font_path, size * S)
    bbb = fb.getbbox("5")
    ImageDraw.Draw(big).text((2 * S - bbb[0], 2 * S - bbb[1]), "5", font=fb, fill=255)
    mask = big.resize((w + 4, h + 4), Image.LANCZOS)
    a.paste(Image.new("RGB", mask.size, yc), (x1 + 1 - w - 2, y0 - 2), mask)
    return a


# ---- 1 kg / 5 kg front artwork ----
art = Image.open(P("atta-1kg-artwork.webp")).convert("RGB")
a = np.asarray(art)
# MRP / lot / dates box on the left back panel (skip the barcode's white strip above it)
for box in white_boxes(a, 170, 832, 500, 960):
    art = fill_box(art, box)
    print("1 kg: filled", box)
art.save(P("atta-1kg-artwork-web.webp"), quality=95)
one_to_five(art).save(P("atta-5kg-artwork.webp"), quality=95)

# ---- 5 kg back ----
src = Image.open(P("atta-5kg-back-source.webp")).convert("RGBA")
rgb = Image.new("RGB", src.size, (0, 0, 0)); rgb.paste(src, mask=src.split()[-1])
s = np.asarray(rgb)
for box in white_boxes(s, 310, 540, 546, 730):
    rgb = fill_box(rgb, box)
    print("5 kg back: filled", box)
# flatten: keep the area inside the old silhouette and drop its old fin seal (x 293-309)
left = rgb.crop((56, 70, 293, 826))
right = rgb.crop((310, 70, 547, 826))
flat = Image.new("RGB", (left.width + right.width, left.height))
flat.paste(left, (0, 0)); flat.paste(right, (left.width, 0))
flat.save(P("atta-5kg-back-web.webp"), quality=95)
print("done")
