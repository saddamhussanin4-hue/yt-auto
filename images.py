"""Branded featured images for Paisa Smart posts, hosted on Google Drive."""
import hashlib, io, os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = "fonts/Poppins-ExtraBold.ttf"
W, H = 1200, 675
PALETTES = [
    ((12, 74, 110), (16, 185, 129)),    # teal
    ((49, 46, 129), (124, 58, 237)),    # indigo violet
    ((15, 23, 42), (14, 165, 233)),     # navy sky
    ((120, 53, 15), (234, 88, 12)),     # amber
    ((6, 78, 59), (101, 163, 13)),      # green
    ((76, 5, 25), (225, 29, 72)),       # rose
]
ACCENT = (250, 204, 21)


def _font(size):
    return ImageFont.truetype(FONT, size)


def _wrap(draw, text, size, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=_font(size)) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def make_image(title, label, path="/tmp/featured.jpg"):
    seed = int(hashlib.md5(title.encode()).hexdigest(), 16)
    c1, c2 = PALETTES[seed % len(PALETTES)]
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        for x in range(0, W, 4):
            k = (x / W) * 0.6 + (y / H) * 0.4
            col = tuple(int(c1[i] * (1 - k) + c2[i] * k) for i in range(3))
            for dx in range(4):
                px[x + dx, y] = col
    # soft decorative circles
    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    for i in range(5):
        r = 90 + (seed >> (i * 5)) % 220
        cx = (seed >> (i * 7)) % W
        cy = (seed >> (i * 9)) % H
        dd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, 18))
    deco = deco.filter(ImageFilter.GaussianBlur(6))
    img = Image.alpha_composite(img.convert("RGBA"), deco).convert("RGB")
    d = ImageDraw.Draw(img)

    # category pill
    label = (label or "Personal Finance").upper()
    f = _font(26)
    lw = d.textlength(label, font=f)
    d.rounded_rectangle((70, 64, 70 + lw + 44, 64 + 50), radius=25, fill=ACCENT)
    d.text((92, 89), label, font=f, fill=(20, 20, 20), anchor="lm")

    # title, auto size, max 4 lines
    size = 76 if W >= H else 96
    while size > 40:
        lines = _wrap(d, title, size, W - 140)
        if len(lines) <= 4:
            break
        size -= 4
    lines = lines[:4]
    lh = int(size * 1.18)
    y = 150 + (4 - len(lines)) * lh // 2 if W >= H else (H - len(lines) * lh) // 2 - 60
    for ln in lines:
        d.text((70, y), ln, font=_font(size), fill="white", stroke_width=2, stroke_fill=(0, 0, 0))
        y += lh

    # brand bar
    d.line((70, H - 105, 190, H - 105), fill=ACCENT, width=6)
    d.text((70, H - 80), "PAISA SMART", font=_font(34), fill="white", anchor="lm")
    d.text((W - 70, H - 80), "paisasmartpk.blogspot.com", font=_font(24), fill=(230, 230, 230), anchor="rm")
    img.save(path, "JPEG", quality=88)
    return path


_folder_cache = {}

def host_on_drive(drive, path, name):
    from googleapiclient.http import MediaFileUpload
    if "id" not in _folder_cache:
        q = "name='Paisa Smart Images' and mimeType='application/vnd.google-apps.folder' and trashed=false"
        res = drive.files().list(q=q, fields="files(id)").execute().get("files", [])
        if res:
            _folder_cache["id"] = res[0]["id"]
        else:
            _folder_cache["id"] = drive.files().create(body={"name": "Paisa Smart Images",
                "mimeType": "application/vnd.google-apps.folder"}, fields="id").execute()["id"]
    f = drive.files().create(body={"name": name, "parents": [_folder_cache["id"]]},
                             media_body=MediaFileUpload(path, mimetype="image/jpeg"), fields="id").execute()
    drive.permissions().create(fileId=f["id"], body={"type": "anyone", "role": "reader"}).execute()
    return f"https://lh3.googleusercontent.com/d/{f['id']}=w1200"


def drive_client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    E = os.environ
    if not E.get("REFRESH_TOKEN"):
        return None
    creds = Credentials(None, refresh_token=E["REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                        client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"],
                        scopes=["https://www.googleapis.com/auth/drive"])
    return build("drive", "v3", credentials=creds)


def image_html(url, title):
    alt = title.replace('"', "'")
    return (f'<div class="separator" style="clear: both; text-align: center;">'
            f'<img src="{url}" alt="{alt}" title="{alt}" width="1200" height="675" '
            f'style="max-width:100%;height:auto;border-radius:10px;" /></div>\n')


def make_pin_image(title, label, path="/tmp/pin.jpg"):
    """Vertical 1000x1500 image for Pinterest."""
    global W, H
    ow, oh = W, H
    W, H = 1000, 1500
    try:
        make_image(title, label, path)
    finally:
        W, H = ow, oh
    return path
