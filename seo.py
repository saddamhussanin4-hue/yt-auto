"""Internal linking for Paisa Smart.
Adds or refreshes a "Read next" block (3 related posts, same category first) at the end of every post.
Posts without the block get it; posts from the last 3 days are refreshed so new articles get linked too.
"""
import os, re, json, datetime, random, html as H
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

E = os.environ
creds = Credentials(None, refresh_token=E["BLOGGER_REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                    client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"])
blogger = build("blogger", "v3", credentials=creds)
BID = E["BLOG_ID"]
MAX_UPDATES = int(E.get("SEO_MAX_UPDATES", "150"))
START, END = "<!--ps-related-->", "<!--/ps-related-->"

posts, req = [], blogger.posts().list(blogId=BID, maxResults=500, fetchBodies=True, status="LIVE")
while req is not None:
    res = req.execute()
    posts += res.get("items", [])
    req = blogger.posts().list_next(req, res)
print("Posts:", len(posts))

now = datetime.datetime.now(datetime.timezone.utc)
def age_days(p):
    try:
        return (now - datetime.datetime.fromisoformat(p["published"].replace("Z", "+00:00"))).days
    except Exception:
        return 999

def related(p):
    labels = p.get("labels", [])
    others = [q for q in posts if q["id"] != p["id"]]
    same = [q for q in others if labels and labels[0] in q.get("labels", [])]
    rest = [q for q in others if q not in same]
    rnd = random.Random(p["id"])
    rnd.shuffle(same)
    rnd.shuffle(rest)
    return (same + rest)[:3]

def block(items):
    lis = "".join(f'<li><a href="{q["url"]}">{H.escape(q["title"])}</a></li>' for q in items)
    return (f'{START}<div class="ps-related" style="margin-top:28px;padding:16px 20px;border-left:4px solid #10b981;'
            f'background:rgba(16,185,129,0.07);border-radius:8px;"><h3 style="margin-top:0;">Read next</h3><ul>{lis}</ul></div>{END}')

updated = 0
for p in posts:
    if updated >= MAX_UPDATES or len(posts) < 4:
        break
    html = p.get("content", "")
    has = "ps-related" in html
    if has and age_days(p) > 3:
        continue
    items = related(p)
    new_block = block(items)
    if has:
        new = re.sub(r"(?:<!--ps-related-->)?<div class=\"ps-related\".*?</ul></div>(?:<!--/ps-related-->)?", lambda m: new_block, html, count=1, flags=re.S)
    else:
        new = html + "\n" + new_block
    if new == html:
        continue
    try:
        blogger.posts().patch(blogId=BID, postId=p["id"], body={"content": new}).execute()
        updated += 1
        print("Linked:", p["title"][:60])
    except Exception as e:
        print("Patch fail:", p["title"][:50], str(e)[:150])
print("Updated posts:", updated)
