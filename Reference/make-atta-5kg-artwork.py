"""Make the 5 kg Atta artwork from the 1 kg print file by changing the net-weight "1" to "5".

usage: python Reference/make-atta-5kg-artwork.py Reference/atta-1kg-artwork.webp Reference/atta-5kg-artwork.webp <badge-preview.png>
"""
import sys, numpy as np
from PIL import Image, ImageDraw, ImageFont
src, dst, prev = sys.argv[1:4]
a = Image.open(src).convert("RGB")
arr = np.asarray(a).astype(int)
# locate the yellow "1" glyph inside the red badge
# the "1" glyph (mapped from the pixels): x 605-619, y 852-873; "kg" starts at x 623
x0, x1, y0, y1 = 605, 619, 852, 873
box = arr[y0:y1 + 1, x0:x1 + 1]
yel = (box[..., 0] > 200) & (box[..., 1] > 160) & (box[..., 2] < 130)
print("glyph", x0, x1, y0, y1)
red = tuple(np.median(arr[860:875, 590:600].reshape(-1, 3), 0).astype(int))
yc = tuple(np.median(box[yel].reshape(-1, 3), 0).astype(int))
d = ImageDraw.Draw(a)
d.rectangle((x0 - 1, y0 - 1, x1 + 1, y1 + 1), fill=red)
h = y1 - y0 + 1
font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 10)
size = 10
while True:
    f = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", size + 1)
    bb = f.getbbox("5")
    if bb[3] - bb[1] > h: break
    size += 1; font = f
bb = font.getbbox("5"); w = bb[2] - bb[0]
# big supersampled draw for a crisp edge
S = 4
big = Image.new("L", ((w + 4) * S, (h + 4) * S), 0)
fb = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", size * S)
bbb = fb.getbbox("5")
ImageDraw.Draw(big).text((2 * S - bbb[0], 2 * S - bbb[1]), "5", font=fb, fill=255)
mask = big.resize((w + 4, h + 4), Image.LANCZOS)
x = x1 + 1 - w            # right-align with where the "1" ended, close to "kg"
a.paste(Image.new("RGB", mask.size, yc), (x - 2, y0 - 2), mask)
a.save(dst, quality=95)
a.crop((575, 830, 705, 900)).resize((520, 280), Image.LANCZOS).save(prev)
print("red", red, "yellow", yc, "size", size, "w", w)
