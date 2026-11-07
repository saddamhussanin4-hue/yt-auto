from PIL import Image, ImageDraw, ImageFont

FONT = "fonts/Poppins-ExtraBold.ttf"
W, H = 1280, 720

# Text ki jagah (x, y, chaurai, unchai). Template ke hisab se yahan adjust karo.
PART_BOX = (70, 470, 560, 70)     # "PART 4:" wali line
TOPIC_BOX = (70, 550, 560, 80)    # topic wali line (blue box ke andar)
PART_COLOR = (255, 214, 10)
TOPIC_COLOR = (255, 255, 255)
TOPIC_BG = (10, 110, 255)


def fit(draw, text, box_w, box_h, max_size=120):
    size = max_size
    while size > 20:
        f = ImageFont.truetype(FONT, size)
        l, t, r, b = draw.textbbox((0, 0), text, font=f)
        if r - l <= box_w and b - t <= box_h:
            return f
        size -= 2
    return ImageFont.truetype(FONT, 20)


def make(template, out, part, topic):
    img = Image.open(template).convert("RGB").resize((W, H))
    d = ImageDraw.Draw(img)

    x, y, w, h = PART_BOX
    label = f"PART {part}:" if part else ""
    if label:
        f = fit(d, label, w, h)
        d.text((x, y), label, font=f, fill=PART_COLOR, stroke_width=3, stroke_fill=(0, 0, 0))

    x, y, w, h = TOPIC_BOX
    topic = topic.upper().strip()
    f = fit(d, topic, w - 40, h - 10)
    l, t, r, b = d.textbbox((0, 0), topic, font=f)
    tw, th = r - l, b - t
    d.rounded_rectangle((x, y, x + tw + 40, y + th + 30), radius=18, fill=TOPIC_BG)
    d.text((x + 20 - l, y + 15 - t), topic, font=f, fill=TOPIC_COLOR)

    img.save(out, "JPEG", quality=92)
    return out
