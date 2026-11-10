import os, re, json, sys, time, requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
import images

E = os.environ
PER_RUN = int(E.get("POSTS_PER_RUN", "4"))
GAP = int(E.get("GAP_SECONDS", "60"))
NO_DISCLAIMER = {"Careers", "College", "GoalSetting", "Success", "Motivation", "SelfDevelopment", "TimeManagement"}
LABELS = {
    "WealthBuilding": "Wealth Building", "PersonalFinance": "Personal Finance", "MoneyAndFinance": "Personal Finance",
    "Finance": "Personal Finance", "BusinessAndFinance": "Business", "Debt": "Debt", "DebtConsolidation": "Debt",
    "Investing": "Investing", "StockMarket": "Investing", "TimeManagement": "Productivity", "GoalSetting": "Self Development",
    "Success": "Self Development", "Motivation": "Self Development", "Careers": "Career", "College": "Students",
    "SelfDevelopment": "Self Development", "OnlineBusiness": "Online Business", "Entrepreneurs": "Online Business",
}

def scrub(t):
    t = re.sub(r"\s*\u2014\s*", ", ", t)
    t = re.sub(r"\s*\u2013\s*", "-", t).replace(" - ", ", ")
    t = re.sub(r"(?i)@?ahm7tech", "", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()

KEYS = [E[k] for k in ["GEMINI_API_KEY"] + [f"GEMINI_API_KEY_{i}" for i in range(2, 6)] if E.get(k)]
print("Gemini keys:", len(KEYS))

def pick_models():
    r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                     params={"key": KEYS[0], "pageSize": 200}, timeout=30)
    r.raise_for_status()
    bad = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "thinking", "exp", "learnlm", "gemma", "omni")
    names = []
    for m in r.json().get("models", []):
        n = m["name"].split("/")[-1]
        if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in n and not any(b in n for b in bad):
            names.append(n)
    names.sort(key=lambda n: ("preview" in n, "lite" in n, [-ord(c) for c in n]))
    return names[:9]

DEAD = set()

RULES = (
    "You are the editor of 'Paisa Smart', a personal finance and career blog for young Pakistanis "
    "(students, freelancers, young professionals). Rewrite the source article into a completely original post: "
    "new structure, new wording, new examples. Keep only the general idea of the source. Rules: "
    "95 percent English, Roman Urdu only in one short closing call to action line. "
    "Use Pakistani context only where it fits naturally (PKR, freelancing, students, local jobs). "
    "Remove every US-specific detail (dollars, US laws, US institutions, US companies) and use general or Pakistan-relevant advice instead. "
    "Never invent statistics, interest rates, laws, prices or company names; if unsure, speak in general terms. "
    "Never use em dashes or en dashes. Avoid robotic bullet lists: write mostly flowing paragraphs, at most one short list. "
    "Vary the format (guide, story-led, question and answer, checklist written as prose). "
    "Length 600 to 900 words. HTML only with <p>, <h2>, <strong>, <ul>, <li>. "
    "Title: maximum 48 characters, clear, no clickbait. "
    "Return JSON with keys: title, html, labels (array of 2 short strings), "
    "fb_caption (a 2 to 3 sentence Facebook teaser for this post in the same 95 percent English style, ending with a question or a reason to click, plus 3 hashtags, no link, no dashes)."
)

def rewrite(item):
    prompt = f"{RULES}\n\nSOURCE TITLE: {item['title']}\nSOURCE TEXT:\n{item['body'][:9000]}"
    last = None
    for attempt in range(5):
        try:
            models = pick_models()
        except Exception as e:
            models, last = [], e
        for key, model in [(k, m) for k in KEYS for m in models if m not in DEAD]:
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    params={"key": key},
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"responseMimeType": "application/json"}},
                    timeout=75)
                if r.status_code == 404:
                    DEAD.add(model)
                r.raise_for_status()
                d = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                if d.get("title") and len(d.get("html", "")) > 1500:
                    print("Gemini model:", model, "| key", KEYS.index(key) + 1)
                    return d
                last = Exception("output chhota ya khali")
            except Exception as e:
                last = e
                print("Model fail:", model, "key", KEYS.index(key) + 1, str(e)[:100])
        wait = 30 * (attempt + 1)
        print(f"AI busy, {wait}s baad dobara ({attempt+1}/5)")
        time.sleep(wait)
    raise last or Exception("no model")

def clean_title(t):
    t = scrub(re.sub(r"<[^>]+>", "", t)).strip(" .:")
    if len(t) > 50:
        t = t[:50].rsplit(" ", 1)[0].strip(" ,:-")
    return t

creds = Credentials(None, refresh_token=E["BLOGGER_REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                    client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"],
                    scopes=["https://www.googleapis.com/auth/blogger"])
blogger = build("blogger", "v3", credentials=creds)
try:
    DRIVE = images.drive_client()
except Exception as e:
    DRIVE = None
    print("Drive client fail:", str(e)[:150])

done = set(l.strip() for l in open("published.txt") if l.strip())
queue = [json.loads(l) for l in open("queue.jsonl", encoding="utf-8")]
todo = [q for q in queue if str(q["id"]) not in done][:PER_RUN]
if not todo:
    print("Queue khatam. Kaam mukammal.")
    sys.exit(0)

for n, item in enumerate(todo):
    print(f"--- Article {item['id']} ({item['folder']}): {item['title']}")
    try:
        d = rewrite(item)
    except Exception as e:
        print("::warning::Gemini free limit khatam, baqi posts agle run me:", str(e)[:200])
        break
    title = clean_title(d["title"])
    html = scrub(d["html"])
    if item["folder"] not in NO_DISCLAIMER:
        html += "<p><em>This article is for educational purposes only and is not financial advice.</em></p>"
    labels = [LABELS.get(item["folder"], "General")]
    labels += [scrub(x) for x in d.get("labels", [])][:2]
    labels = list(dict.fromkeys(l for l in labels if l))
    feat_url = None
    try:
        if DRIVE is not None:
            img_path = images.make_image(title, labels[0])
            url = images.host_on_drive(DRIVE, img_path, f"post-{item['id']}.jpg")
            html = images.image_html(url, title) + html
            feat_url = url
            print("Image:", url)
    except Exception as e:
        print("Image fail (post bina image ke jayegi):", str(e)[:200])
    body = {"kind": "blogger#post", "title": title, "content": html, "labels": labels}
    post = blogger.posts().insert(blogId=E["BLOG_ID"], body=body, isDraft=False).execute()
    print("Published:", post.get("url"))
    if n == 0 and E.get("FB_PAGE_TOKEN"):
        try:
            cap = scrub(d.get("fb_caption") or title)
            fr = requests.post("https://graph.facebook.com/v21.0/me/feed", timeout=60,
                               data={"message": cap, "link": post.get("url"), "access_token": E["FB_PAGE_TOKEN"]})
            print("Facebook:", fr.status_code, fr.json().get("id", fr.text[:200]))
        except Exception as e:
            print("Facebook post fail (blog post theek hai):", str(e)[:200])
    if E.get("TELEGRAM_BOT_TOKEN"):
        try:
            import html as _h
            teaser = scrub(d.get("fb_caption") or "")
            cap = f"<b>{_h.escape(title)}</b>\n\n{_h.escape(teaser)}\n\n👉 <a href=\"{post.get('url')}\">Poora article parhein</a>"
            tg = f"https://api.telegram.org/bot{E['TELEGRAM_BOT_TOKEN']}"
            chat = E.get("TELEGRAM_CHAT", "@paisasmartpk")
            if feat_url:
                tr = requests.post(f"{tg}/sendPhoto", timeout=60, data={"chat_id": chat, "photo": feat_url,
                                   "caption": cap[:1024], "parse_mode": "HTML"})
            else:
                tr = requests.post(f"{tg}/sendMessage", timeout=60, data={"chat_id": chat, "text": cap[:4000],
                                   "parse_mode": "HTML"})
            print("Telegram:", tr.status_code, tr.text[:120] if tr.status_code != 200 else "ok")
        except Exception as e:
            print("Telegram fail (blog post theek hai):", str(e)[:200])
    if E.get("PINTEREST_TOKEN") and DRIVE is not None:
        try:
            ph = {"Authorization": f"Bearer {E['PINTEREST_TOKEN']}", "Content-Type": "application/json"}
            api = "https://api.pinterest.com/v5"
            boards = requests.get(f"{api}/boards", headers=ph, timeout=30, params={"page_size": 100}).json().get("items", [])
            board = next((b for b in boards if b["name"] == "Paisa Smart: Money and Career Tips"), None)
            if not board:
                board = requests.post(f"{api}/boards", headers=ph, timeout=30, json={
                    "name": "Paisa Smart: Money and Career Tips",
                    "description": "Simple money, saving, budgeting, career and freelancing guides for young Pakistanis."}).json()
            pin_path = images.make_pin_image(title, labels[0])
            pin_url = images.host_on_drive(DRIVE, pin_path, f"pin-{item['id']}.jpg")
            text = re.sub(r"<[^>]+>", " ", html)
            text = re.sub(r"\s+", " ", text).strip()
            pr = requests.post(f"{api}/pins", headers=ph, timeout=60, json={
                "board_id": board["id"], "title": title[:100], "link": post.get("url"),
                "description": (scrub(d.get("fb_caption") or text[:400]))[:500],
                "media_source": {"source_type": "image_url", "url": pin_url}})
            print("Pinterest:", pr.status_code, pr.text[:150])
        except Exception as e:
            print("Pinterest fail (blog post theek hai):", str(e)[:200])
    with open("published.txt", "a") as f:
        f.write(str(item["id"]) + "\n")
    if n < len(todo) - 1:
        time.sleep(GAP)
