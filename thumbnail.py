from PIL import Image, ImageDraw, ImageFont

FONT = "fonts/Poppins-ExtraBold.ttf"
W, H = 1280, 720

# Template ki khali patti: x 72 se 668 tak, y 484 se 596 tak
LEFT = 72
RIGHT = 668
TOP = 486
BOTTOM = 594
PART_COLOR = (250, 190, 50)       # sunehri
TOPIC_COLOR = (255, 255, 255)
BOX_LEFT_COLOR = (30, 120, 220)
BOX_RIGHT_COLOR = (40, 170, 235)


def font(size):
    return ImageFont.truetype(FONT, size)


def fit(draw, text, max_w, max_h, start=96):
    size = start
    while size > 24:
        f = font(size)
        l, t, r, b = draw.textbbox((0, 0), text, font=f)
        if r - l <= max_w and b - t <= max_h:
            return f
        size -= 2
    return font(24)


def make(template, out, part, topic):
    img = Image.open(template).convert("RGB").resize((W, H))
    d = ImageDraw.Draw(img)
    mid = (TOP + BOTTOM) // 2
    x = LEFT

    if part:
        label = f"PART {part}:"
        f = font(84)
        l, t, r, b = d.textbbox((0, 0), label, font=f)
        lw = r - l
        # bohat lamba label ho to chhota kar do
        if lw > 260:
            f = fit(d, label, 260, 90, 84)
            l, t, r, b = d.textbbox((0, 0), label, font=f)
            lw = r - l
        d.text((x - l, mid - (t + b) // 2), label, font=f, fill=PART_COLOR,
               stroke_width=2, stroke_fill=(15, 15, 25))
        x += lw + 26

    topic = topic.upper().strip()
    max_w = RIGHT - x - 56
    f = fit(d, topic, max_w, 70, 84)
    lines = [topic]
    if f.size < 56 and " " in topic:
        words = topic.split()
        best = None
        for i in range(1, len(words)):
            l1, l2 = " ".join(words[:i]), " ".join(words[i:])
            score = abs(len(l1) - len(l2))
            if best is None or score < best[0]:
                best = (score, l1, l2)
        lines = [best[1], best[2]]
        longest = max(lines, key=len)
        f = fit(d, longest, max_w, 40, 60)
    sizes = [d.textbbox((0, 0), ln, font=f) for ln in lines]
    tw = max(r - l for l, t, r, b in sizes)
    box_h = 104
    bx0, bx1 = x, min(x + tw + 56, RIGHT)
    by0, by1 = mid - box_h // 2, mid + box_h // 2
    skew = 18
    # gradient wala parallelogram
    box = Image.new("RGB", (bx1 - bx0, box_h))
    bd = ImageDraw.Draw(box)
    for i in range(bx1 - bx0):
        k = i / max(1, bx1 - bx0 - 1)
        c = tuple(int(BOX_LEFT_COLOR[j] * (1 - k) + BOX_RIGHT_COLOR[j] * k) for j in range(3))
        bd.line((i, 0, i, box_h), fill=c)
    m = Image.new("L", box.size, 0)
    ImageDraw.Draw(m).polygon([(skew, 0), (box.width, 0), (box.width - skew, box_h), (0, box_h)], fill=255)
    img.paste(box, (bx0, by0), m)
    n = len(lines)
    line_h = 44 if n == 2 else 0
    for i, ln in enumerate(lines):
        l, t, r, b = sizes[i]
        cy = mid + (i - (n - 1) / 2) * line_h
        d.text((bx0 + 28 - l, cy - (t + b) // 2), ln, font=f, fill=TOPIC_COLOR,
               stroke_width=1, stroke_fill=(10, 40, 90))

    img.save(out, "JPEG", quality=92)
    return out
