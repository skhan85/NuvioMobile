import numpy as np
from PIL import Image, ImageFilter, ImageDraw, ImageFont
src = Image.open('khanflix-icon-1024.png').convert('RGB')
a = np.asarray(src).astype(np.float64)
H, W, _ = a.shape
lum = a.mean(axis=2)
mask = Image.fromarray(((a.max(axis=2) > 150).astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(61))
bgpix = np.asarray(mask) == 0
yy, xx = np.mgrid[0:H, 0:W] / 1023.0
def terms(x, y):
    return np.stack([np.ones_like(x), x, y, x*x, y*y, x*y, x**3, y**3, x*x*y, x*y*y], -1)
T = terms(xx, yy)
coef = [np.linalg.lstsq(T[bgpix], a[..., c][bgpix], rcond=None)[0] for c in range(3)]
def background(w, h, aspect_from_icon=True):
    # Map a w x h canvas onto the icon's 0..1 square (stretch), so colours match the icon.
    y, x = np.mgrid[0:h, 0:w]
    x = x / (w - 1); y = y / (h - 1)
    t = terms(x, y)
    img = np.stack([t @ coef[c] for c in range(3)], -1)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
bg = np.asarray(background(W, H)).astype(np.float64)
# Front layer: the K (with its glow) on transparency. Colour = un-premultiplied over bg.
diff = np.clip(a - bg, 0, None)
alpha = np.clip(diff.max(axis=2) / 160.0, 0, 1) ** 0.8
alpha[alpha < 0.03] = 0
alpha[bgpix] = 0
with np.errstate(divide='ignore', invalid='ignore'):
    fg = np.where(alpha[..., None] > 0, bg + (a - bg) / np.maximum(alpha[..., None], 1e-3), 0)
fg = np.clip(fg, 0, 255)
front = Image.fromarray(np.dstack([fg, alpha * 255]).astype(np.uint8), 'RGBA')
bbox = front.getbbox(); print('K bbox', bbox)
k = front.crop(bbox)
front.save('front-1024.png')
# check recomposition
comp = Image.alpha_composite(background(W, H).convert('RGBA'), front).convert('RGB')
err = np.abs(np.asarray(comp).astype(int) - a.astype(int)).mean(); print('recompose err', err)

out = {}
def stack(w, h, scale_k):
    b = background(w, h)
    f = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    kh = int(h * scale_k); kw = int(k.width * kh / k.height)
    kk = k.resize((kw, kh), Image.LANCZOS)
    f.paste(kk, ((w - kw) // 2, (h - kh) // 2), kk)
    return b, f
for name, (w, h) in {'icon': (400, 240), 'icon@2x': (800, 480), 'store': (1280, 768)}.items():
    b, f = stack(w, h, 0.62)
    b.save(f'tv-{name}-back.png'); f.save(f'tv-{name}-front.png')
    Image.alpha_composite(b.convert('RGBA'), f).convert('RGB').save(f'tv-{name}-preview.png')
# Wordmark
font = ImageFont.truetype('/home/claude/w/tsrc/tvosApp/NuvioTV/Fonts/inter_variable.ttf', 200)
try:
    font.set_variation_by_name('Black')
except Exception:
    try: font.set_variation_by_axes([900])
    except Exception as e: print('font var', e)
def lockup(w, h, kscale=0.42):
    b = background(w, h).convert('RGBA')
    kh = int(h * kscale); kw = int(k.width * kh / k.height)
    kk = k.resize((kw, kh), Image.LANCZOS)
    size = int(kh * 0.62)
    f = font.font_variant(size=size)
    try: f.set_variation_by_axes([32, 800])
    except Exception: pass
    d = ImageDraw.Draw(b)
    text = 'KHANFLIX'
    tb = d.textbbox((0, 0), text, font=f)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    gap = int(kh * 0.18)
    total = kw + gap + tw
    x0 = (w - total) // 2
    b.paste(kk, (x0, (h - kh) // 2), kk)
    d.text((x0 + kw + gap - tb[0], (h - th) // 2 - tb[1]), text, font=f, fill=(244, 240, 255, 255))
    return b.convert('RGB')
for name, (w, h) in {'topshelf': (1920, 720), 'topshelf@2x': (3840, 1440), 'topshelfwide': (2320, 720), 'topshelfwide@2x': (4640, 1440), 'launch': (1920, 1080)}.items():
    lockup(w, h, 0.42 if 'launch' not in name else 0.30).save(f'tv-{name}.png')
src.save('ios-icon-1024.png')

def lockup_transparent(w, h, target_w):
    # K + wordmark on transparency, scaled so the pair is target_w wide.
    kh = 300
    kk = k.resize((int(k.width * kh / k.height), kh), Image.LANCZOS)
    f = font.font_variant(size=int(kh * 0.62)); f.set_variation_by_axes([32, 800])
    tmp = Image.new('RGBA', (1, 1)); d = ImageDraw.Draw(tmp)
    tb = d.textbbox((0, 0), 'KHANFLIX', font=f); tw, th = tb[2] - tb[0], tb[3] - tb[1]
    gap = int(kh * 0.18)
    canvas = Image.new('RGBA', (kk.width + gap + tw, kh), (0, 0, 0, 0))
    canvas.paste(kk, (0, 0), kk)
    ImageDraw.Draw(canvas).text((kk.width + gap - tb[0], (kh - th) // 2 - tb[1]), 'KHANFLIX', font=f, fill=(244, 240, 255, 255))
    s = target_w / canvas.width
    canvas = canvas.resize((target_w, int(kh * s)), Image.LANCZOS)
    out = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    out.paste(canvas, ((w - canvas.width) // 2, (h - canvas.height) // 2), canvas)
    return out
lockup_transparent(2048, 2048, 1100).save('tv-splash-2048.png')
