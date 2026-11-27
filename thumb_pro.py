"""Professional course thumbnail (1280x720).

Layout:
  - background: blurred, darkened frame from the video + navy gradient
  - right: the actual video frame as a tilted "screen" card with glow
  - left: course pill, big PART number, topic headline, instructor line

Usage from upload.py:
    from thumb_pro import make_pro
    make_pro("/tmp/frame.jpg", "/tmp/thumb.jpg", part_no, topic, cfg)
"""
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1280, 720
FONT_DIR = "fonts/"


def _font(name, size):
    return ImageFont.truetype(FONT_DIR + name, size)


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _wrap(draw, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _fit_lines(draw, text, max_w, max_lines, start, minimum, name):
    size = start
    while size >= minimum:
        f = _font(name, size)
        lines = _wrap(draw, text, f, max_w)
        if len(lines) <= max_lines and all(draw.textlength(l, font=f) <= max_w for l in lines):
            return f, lines
        size -= 4
    f = _font(name, minimum)
    return f, _wrap(draw, text, f, max_w)[:max_lines]


def _rounded(img, radius):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1], radius, fill=255)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def make_pro(frame_path, out, part, topic, cfg=None):
    cfg = cfg or {}
    accent = _hex(cfg.get("accent", "#FF7A1A"))
    navy = _hex(cfg.get("bg", "#0A0F24"))
    pill_text = cfg.get("pill", "COURSE").upper()
    byline = cfg.get("byline", "")

    try:
        frame = Image.open(frame_path).convert("RGB")
    except Exception:
        frame = Image.new("RGB", (1280, 720), (40, 44, 60))

    # ---- background: blurred frame + navy gradient
    bg = frame.resize((W, H)).filter(ImageFilter.GaussianBlur(28))
    bg = Image.blend(bg, Image.new("RGB", (W, H), navy), 0.72)
    grad = Image.new("L", (W, 1))
    for x in range(W):
        grad.putpixel((x, 0), int(255 * max(0.0, 1 - x / (W * 0.75))))
    grad = grad.resize((W, H))
    bg = Image.composite(Image.new("RGB", (W, H), navy), bg, grad).convert("RGBA")

    # soft accent glow behind the card
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([700, 120, 1300, 680], fill=accent + (150,))
    bg = Image.alpha_composite(bg, glow.filter(ImageFilter.GaussianBlur(90)))

    # ---- right: video frame card
    cw, ch = 600, 338
    card = frame.resize((cw, ch))
    card = _rounded(card, 22)
    border = Image.new("RGBA", (cw + 12, ch + 12), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle([0, 0, cw + 11, ch + 11], 28, fill=(255, 255, 255, 255))
    border.paste(card, (6, 6), card)
    tilted = border.rotate(-4, resample=Image.BICUBIC, expand=True)
    pad = 70
    shadow = Image.new("RGBA", (tilted.size[0] + 2 * pad, tilted.size[1] + 2 * pad), (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 170), (pad, pad), tilted.split()[3])
    shadow = shadow.filter(ImageFilter.GaussianBlur(22))
    cx, cy = 612, 196
    sx, sy = cx + 14 - pad, cy + 22 - pad
    crop = shadow.crop((max(0, -sx), max(0, -sy), shadow.size[0], shadow.size[1]))
    bg.alpha_composite(crop.crop((0, 0, min(crop.size[0], W - max(sx, 0)), min(crop.size[1], H - max(sy, 0)))),
                       (max(sx, 0), max(sy, 0)))
    bg.alpha_composite(tilted, (cx, cy))

    d = ImageDraw.Draw(bg)
    left = 64

    # ---- course pill
    pf = _font("Poppins-Bold.ttf", 26)
    pw = d.textlength(pill_text, font=pf)
    d.rounded_rectangle([left, 56, left + pw + 44, 56 + 52], 26, fill=accent)
    d.text((left + 22, 56 + 26), pill_text, font=pf, fill=(255, 255, 255), anchor="lm")

    # ---- PART number
    y = 140
    if part:
        lf = _font("Poppins-SemiBold.ttf", 34)
        d.text((left + 4, y), "PART", font=lf, fill=(210, 215, 230))
        nf = _font("Poppins-ExtraBold.ttf", 150)
        num = f"{int(part):02d}"
        d.text((left - 4, y + 18), num, font=nf, fill=accent)
        y += 200
    else:
        y += 40

    # ---- topic headline (max 3 lines)
    topic = (topic or "").strip().upper()
    tf, lines = _fit_lines(d, topic, 500, 3, 78, 44, "Poppins-ExtraBold.ttf")
    lh = int(tf.size * 1.08)
    for i, line in enumerate(lines):
        yy = y + i * lh
        d.text((left + 3, yy + 4), line, font=tf, fill=(0, 0, 0, 160))
        d.text((left, yy), line, font=tf, fill=(255, 255, 255))

    # ---- byline
    if byline:
        bf = _font("Poppins-Medium.ttf", 28)
        d.rectangle([left, H - 74, left + 6, H - 40], fill=accent)
        d.text((left + 20, H - 57), byline, font=bf, fill=(220, 225, 240), anchor="lm")

    bg.convert("RGB").save(out, "JPEG", quality=92)
    return out


if __name__ == "__main__":
    import sys
    make_pro(sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4],
             {"pill": "Logo Design Course", "byline": "by Arslan Ali"})
