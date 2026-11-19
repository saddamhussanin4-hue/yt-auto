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
IG, TOK = E.get("IG_USER_ID"), E.get("FB_PAGE_TOKEN")

try:
    state = json.load(open("ig_state.json"))
except Exception:
    state = {"posted": [], "runs": 0}

T = E.get("TARGET") or "ig"
PK, RK = ("posted", "runs") if T == "ig" else ("fb_posted", "fb_runs")
state.setdefault(PK, [])
state.setdefault(RK, 0)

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

todo = [p for p in posts if p["id"] not in state[PK] and image(p)]
if not todo:
    print("Instagram ke liye koi nayi post nahi")
    raise SystemExit(0)
todo.sort(key=lambda p: p["published"])
pick = todo[-1] if state[RK] % 2 == 0 else todo[0]
state[RK] += 1

text = html.unescape(re.sub(r"<[^>]+>", " ", pick["content"]))
text = re.sub(r"\s+", " ", text).replace("This article is for educational purposes only and is not financial advice.", "").strip()
teaser = text[:330].rsplit(" ", 1)[0] + "..."
tags = " ".join("#" + re.sub(r"[^A-Za-z0-9]", "", l) for l in (pick.get("labels") or [])[:3])
caption = (f"{pick['title']}\n\n{teaser}\n\nPoora article parhne ke liye bio mein link 👆\n\n"
           f"#paisasmart #personalfinance #pakistan #moneytips #savingmoney {tags}").strip()[:2150]

# Meta Graph API block ki wajah se ab post seedha Instagram/Facebook nahi jaati.
# Post Google Sheet "Paisa Smart IG Queue" mein nayi row banti hai:
#   tab "Queue" -> Zapier -> Instagram, tab "FB" -> Zapier -> Facebook Page.
dc = Credentials(None, refresh_token=E["REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                 client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"],
                 scopes=["https://www.googleapis.com/auth/drive"])
drive = build("drive", "v3", credentials=dc)
sheets = build("sheets", "v4", credentials=dc)
NAME = "Paisa Smart IG Queue"
TAB = "Queue" if T == "ig" else "FB"
HEAD = ["image_url", "caption", "title", "post_id"] if T == "ig" else ["message", "link", "image_url", "title", "post_id"]
found = drive.files().list(q=f"name = '{NAME}' and mimeType = 'application/vnd.google-apps.spreadsheet' and trashed = false",
                           fields="files(id)").execute().get("files", [])
if found:
    sid = found[0]["id"]
else:
    sid = sheets.spreadsheets().create(body={"properties": {"title": NAME}, "sheets": [{"properties": {"title": "Queue"}}]},
                                       fields="spreadsheetId").execute()["spreadsheetId"]
    sheets.spreadsheets().values().update(spreadsheetId=sid, range="Queue!A1:D1", valueInputOption="RAW",
                                          body={"values": [["image_url", "caption", "title", "post_id"]]}).execute()
    print("Sheet bani:", NAME)
tabs = [s["properties"]["title"] for s in sheets.spreadsheets().get(spreadsheetId=sid, fields="sheets.properties.title").execute()["sheets"]]
if TAB not in tabs:
    sheets.spreadsheets().batchUpdate(spreadsheetId=sid, body={"requests": [{"addSheet": {"properties": {"title": TAB}}}]}).execute()
    sheets.spreadsheets().values().update(spreadsheetId=sid, range=f"{TAB}!A1", valueInputOption="RAW",
                                          body={"values": [HEAD]}).execute()
    print("Tab bana:", TAB)
if E.get("IG_SETUP_ONLY"):
    print("Setup only, koi post queue nahi hui")
    raise SystemExit(0)

if T == "ig":
    row = [image(pick), caption, pick["title"], pick["id"]]
else:
    msg = f"{pick['title']}\n\n{teaser}\n\nPoora article yahan parhein 👇\n\n#paisasmart #personalfinance #pakistan {tags}".strip()
    row = [msg, pick["url"], image(pick), pick["title"], pick["id"]]
sheets.spreadsheets().values().append(spreadsheetId=sid, range=f"{TAB}!A:E", valueInputOption="RAW",
                                      insertDataOption="INSERT_ROWS", body={"values": [row]}).execute()
state[PK].append(pick["id"])
json.dump(state, open("ig_state.json", "w"), indent=1)
print(T.upper(), "queue (Zapier) me gaya:", pick["title"])
