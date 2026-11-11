"""Posts Paisa Smart blog posts to Instagram (@paisa_smartpk), one per run.
Even runs post the newest post not yet on Instagram, odd runs post the oldest one,
so new content goes out while the back catalogue drips in slowly.
Progress is kept in ig_state.json.
"""
import os, re, json, time, html, requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

E = os.environ
G = "https://graph.facebook.com/v21.0"
IG, TOK = E["IG_USER_ID"], E["FB_PAGE_TOKEN"]

try:
    state = json.load(open("ig_state.json"))
except Exception:
    state = {"posted": [], "runs": 0}

creds = Credentials(None, refresh_token=E["BLOGGER_REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                    client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"])
blogger = build("blogger", "v3", credentials=creds)
posts, req = [], blogger.posts().list(blogId=E["BLOG_ID"], maxResults=100, status="LIVE",
                                       fields="items(id,title,url,content,labels,published),nextPageToken")
while req is not None:
    res = req.execute()
    posts += res.get("items", [])
    req = blogger.posts().list_next(req, res)

def image(p):
    m = re.search(r'<img[^>]+src="(https://lh3\.googleusercontent\.com/d/[^"=]+)', p.get("content", ""))
    return m.group(1) + "=w1080" if m else None

todo = [p for p in posts if p["id"] not in state["posted"] and image(p)]
if not todo:
    print("Instagram ke liye koi nayi post nahi")
    raise SystemExit(0)
todo.sort(key=lambda p: p["published"])
pick = todo[-1] if state["runs"] % 2 == 0 else todo[0]
state["runs"] += 1

text = html.unescape(re.sub(r"<[^>]+>", " ", pick["content"]))
text = re.sub(r"\s+", " ", text).replace("This article is for educational purposes only and is not financial advice.", "").strip()
teaser = text[:330].rsplit(" ", 1)[0] + "..."
tags = " ".join("#" + re.sub(r"[^A-Za-z0-9]", "", l) for l in (pick.get("labels") or [])[:3])
caption = (f"{pick['title']}\n\n{teaser}\n\nPoora article parhne ke liye bio mein link 👆\n\n"
           f"#paisasmart #personalfinance #pakistan #moneytips #savingmoney {tags}").strip()[:2150]

c = requests.post(f"{G}/{IG}/media", timeout=60,
                  data={"image_url": image(pick), "caption": caption, "access_token": TOK}).json()
if "id" not in c:
    print("Container fail:", json.dumps(c)[:300])
    raise SystemExit(1)
for _ in range(20):
    s = requests.get(f"{G}/{c['id']}", params={"fields": "status_code", "access_token": TOK}, timeout=30).json()
    if s.get("status_code") in ("FINISHED", "ERROR"):
        break
    time.sleep(5)
r = requests.post(f"{G}/{IG}/media_publish", timeout=60, data={"creation_id": c["id"], "access_token": TOK}).json()
print("Instagram:", pick["title"], "|", json.dumps(r)[:200])
if "id" in r:
    state["posted"].append(pick["id"])
json.dump(state, open("ig_state.json", "w"), indent=1)
if "id" not in r:
    raise SystemExit(1)
