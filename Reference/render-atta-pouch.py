"""Render a realistic filled pillow-pouch mockup from flat printer artwork.

usage: python Reference/render-atta-pouch.py <artwork> <outdir> [fill] [back-panels]
  fill: 1.0 = 1 kg pouch (default); use ~1.3 for the fuller 5 kg pouch
  back-panels: optional ready-made flat back (both panels side by side) instead of the artwork's side panels

  1 kg: python Reference/render-atta-pouch.py Reference/atta-1kg-artwork-web.webp out1
  5 kg: python Reference/render-atta-pouch.py Reference/atta-5kg-artwork.webp out5 1.3 Reference/atta-5kg-back-web.webp
  (run Reference/prepare-atta-art.py first)
Writes atta-front.png and atta-back.png (RGBA, 628x900) into outdir.
"""
import sys, os
import numpy as np
from PIL import Image, ImageFilter

ART, OUT = sys.argv[1], sys.argv[2]
FILL = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
art = Image.open(ART).convert("RGB")

# Guide lines detected in the 1600x1152 print file (3.31 px/mm)
Y_TOP, Y_BOT = 196, 1077            # printable body (inside 15 mm seals)
X_L_FIN, X_L, X_F1, X_F2, X_R, X_R_FIN = 116, 165, 505, 1183, 1522, 1572

# side-gusset strips (vertical "Chakki Atta" bands) straddle each fold by ~42 px;
# they wrap round the bag's sides, so the faces are cropped inside them
STRIP = 42
front_art = art.crop((X_F1 + STRIP, Y_TOP, X_F2 - STRIP, Y_BOT))
right = art.crop((X_F2 + STRIP, Y_TOP, X_R - 4, Y_BOT))
left = art.crop((X_L + 4, Y_TOP, X_F1 - STRIP, Y_BOT))
back_art = Image.new("RGB", (right.width + left.width, Y_BOT - Y_TOP))
back_art.paste(right, (0, 0)); back_art.paste(left, (right.width, 0))
if len(sys.argv) > 4:
    back_art = Image.open(sys.argv[4]).convert("RGB")
SEAL_RGB = np.median(np.asarray(art.crop((560, 230, 640, 260))).reshape(-1, 3), 0) / 255.0

S = 2                                # supersample
W, H = 628 * S, 900 * S
SEAL = 44 * S                        # crimped seal height
MARGIN_X = 8 * S
BAG_W = W - 2 * MARGIN_X
TOP, BOT = 10 * S, H - 10 * S        # bag outer extent
BODY_T, BODY_B = TOP + SEAL, BOT - SEAL
rng = np.random.default_rng(7)


def smooth_noise(shape, scale, seed):
    r = np.random.default_rng(seed)
    small = r.random((max(2, shape[0] // scale), max(2, shape[1] // scale)))
    im = Image.fromarray((small * 255).astype(np.uint8)).resize(shape[::-1], Image.BICUBIC)
    return np.asarray(im).astype(np.float32) / 255.0


def render(panel, fin_seal=False):
    src = np.asarray(panel).astype(np.float32) / 255.0
    sh, sw = src.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx = W / 2.0

    # vertical position inside body 0..1
    v = np.clip((yy - BODY_T) / (BODY_B - BODY_T), 0, 1)
    # puff amount: 0 at seals, 1 in the middle (flat-topped)
    puff = np.clip(np.sin(np.pi * v), 0, 1) ** 0.55
    # silhouette: sides pinch in where the bag is fullest
    half = BAG_W / 2.0 * (1 - 0.045 * FILL * puff)
    in_seal = (yy < BODY_T) | (yy > BODY_B)
    half = np.where(in_seal, BAG_W / 2.0, half)
    u = (xx - cx) / half                         # -1..1 across the bag

    # horizontal wrap: art compresses toward the sides as it curves away
    theta = min(1.05 * FILL, 1.45) * puff + 1e-4
    uc = np.clip(u, -1, 1)
    s = np.arcsin(np.clip(uc * np.sin(theta), -1, 1)) / theta
    # vertical: art compresses toward the seals
    tv = v + 0.035 * np.sin(2 * np.pi * v) * -1
    sx = (s + 1) / 2 * (sw - 1)
    sy = np.clip(tv, 0, 1) * (sh - 1)

    # wrinkles gathered at the seals
    d_top = np.clip((yy - BODY_T) / (70 * S), 0, None)
    d_bot = np.clip((BODY_B - yy) / (70 * S), 0, None)
    wr = np.zeros_like(xx)
    for k, (f, a, ph) in enumerate([(9, 1.0, 0.3), (17, 0.6, 1.7), (29, 0.35, 2.9), (5, 0.8, 0.9)]):
        wr += a * np.sin(u * np.pi * f + ph + 0.8 * np.sin(u * 3 + k))
    wr_top = wr * np.exp(-d_top * 2.2)
    wr_bot = np.roll(wr, 37 * S, axis=1) * np.exp(-d_bot * 2.2)
    wrinkle = (wr_top + wr_bot) * (~in_seal)
    # displace art slightly along wrinkles
    sy = sy + wrinkle * 1.6 * S * (sh / H)

    # sample artwork (bilinear)
    x0 = np.clip(np.floor(sx).astype(int), 0, sw - 2); fx = (sx - x0)[..., None]
    y0 = np.clip(np.floor(sy).astype(int), 0, sh - 2); fy = (sy - y0)[..., None]
    col = (src[y0, x0] * (1 - fx) * (1 - fy) + src[y0, x0 + 1] * fx * (1 - fy)
           + src[y0 + 1, x0] * (1 - fx) * fy + src[y0 + 1, x0 + 1] * fx * fy)

    # seals: continue the artwork's edge colour, slightly flattened
    seal_col = (SEAL_RGB * 0.92).astype(np.float32)
    col = np.where(in_seal[..., None], seal_col, col)

    # ---- height field and lighting ----
    z = puff * np.sqrt(np.clip(1 - uc ** 2, 0, 1)) ** 0.8 * 1.0
    z = z + wrinkle * 0.012
    z = z + (smooth_noise((H, W), 60 * S, 3) - 0.5) * 0.02 * puff
    gy, gx = np.gradient(z * 260 * S)
    n = np.stack([-gx, -gy, np.full_like(gx, 1.0)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    L = np.array([-0.45, -0.55, 0.70]); L /= np.linalg.norm(L)
    diff = np.clip((n * L).sum(-1), 0, 1)
    Hv = L + np.array([0, 0, 1.0]); Hv /= np.linalg.norm(Hv)
    spec = np.clip((n * Hv).sum(-1), 0, 1) ** 60

    shade = 0.62 + 0.48 * diff
    # edge falloff (ambient occlusion as the film turns away)
    edge = np.clip(1 - np.abs(uc) ** 6, 0, 1)
    shade *= 0.80 + 0.20 * edge
    shade = np.where(in_seal, 1.0, shade)

    # glossy film streaks: soft vertical bands that follow the curvature
    gloss = (np.exp(-((u + 0.52) / 0.07) ** 2) * 0.55 + np.exp(-((u - 0.62) / 0.05) ** 2) * 0.30
             + np.exp(-((u + 0.30) / 0.025) ** 2) * 0.25)
    gloss *= puff ** 1.5 * (0.6 + 0.8 * smooth_noise((H, W), 90 * S, 11))
    hl = np.clip(spec * 0.45 + gloss * 0.32 + np.clip(wrinkle, 0, None) * 0.10 * (1 - puff), 0, 1)
    shadow_wr = np.clip(-wrinkle, 0, None) * 0.07 * (1 - puff)

    rgb = col * shade[..., None] * (1 - shadow_wr[..., None])
    rgb = rgb + (1 - rgb) * hl[..., None]

    # ---- seals: crimp texture, inner seal line, serrated edge ----
    crimp = 0.5 + 0.5 * np.sin(xx / (3.2 * S) * np.pi)
    seal_shade = 0.86 + 0.14 * crimp
    rim_t = np.exp(-((yy - (BODY_T - 2 * S)) / (3 * S)) ** 2)
    rim_b = np.exp(-((yy - (BODY_B + 2 * S)) / (3 * S)) ** 2)
    seal_mask = in_seal.astype(np.float32)
    rgb = rgb * np.where(in_seal, seal_shade, 1.0)[..., None]
    rgb = rgb * (1 - 0.35 * (rim_t + rim_b)[..., None] * seal_mask[..., None])
    # light catching the top face of each seal
    seal_hl = (np.exp(-((yy - (TOP + SEAL * 0.35)) / (6 * S)) ** 2)
               + np.exp(-((yy - (BOT - SEAL * 0.65)) / (6 * S)) ** 2)) * seal_mask * 0.18
    rgb = rgb + (1 - rgb) * seal_hl[..., None]

    # back: vertical fin seal in the centre
    if fin_seal:
        fin_w = 9 * S
        dfin = (xx - cx) / fin_w
        fin = np.exp(-dfin ** 2 * 0.8)
        rgb = rgb * (1 - 0.30 * np.exp(-((xx - cx - fin_w) / (2.5 * S)) ** 2)[..., None])
        rgb = rgb + (1 - rgb) * (0.30 * fin * np.exp(-((xx - cx + 2 * S) / (2 * S)) ** 2))[..., None]
        rgb = rgb * (1 - 0.10 * fin * (0.5 + 0.5 * np.sin(yy / (3.2 * S) * np.pi)))[..., None]

    # ---- silhouette alpha ----
    tooth = 3.0 * S * (np.abs(((xx / (6 * S)) % 1) - 0.5) * 2)       # zigzag cut
    inside = (np.abs(xx - cx) <= half) & (yy >= TOP + tooth) & (yy <= BOT - tooth)
    # rounded corners where body meets seal
    alpha = inside.astype(np.float32)

    rgba = np.dstack([np.clip(rgb, 0, 1), alpha])
    im = Image.fromarray((rgba * 255).astype(np.uint8))
    im = im.resize((W // S, H // S), Image.LANCZOS)
    return im


def add_shadow(im):
    a = np.asarray(im.split()[-1]).astype(np.float32) / 255
    # soft contact shadow under the bag, kept subtle so the site's own styling dominates
    base = Image.new("RGBA", im.size, (0, 0, 0, 0))
    return Image.alpha_composite(base, im)


os.makedirs(OUT, exist_ok=True)
add_shadow(render(front_art)).save(os.path.join(OUT, "atta-front.png"))
add_shadow(render(back_art, fin_seal=True)).save(os.path.join(OUT, "atta-back.png"))
print("ok")
