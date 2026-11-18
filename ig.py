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

# Meta Graph API block ki wajah se ab post seedha Instagram nahi jaati.
# Post ek Google Sheet ("Paisa Smart IG Queue") mein nayi row banti hai,
# Zapier us row ko utha ke Instagram for Business pe publish karta hai.
dc = Credentials(None, refresh_token=E["REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                 client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"],
                 scopes=["https://www.googleapis.com/auth/drive"])
drive = build("drive", "v3", credentials=dc)
sheets = build("sheets", "v4", credentials=dc)
NAME = "Paisa Smart IG Queue"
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
if E.get("IG_SETUP_ONLY"):
    print("Setup only, koi post queue nahi hui")
    raise SystemExit(0)

sheets.spreadsheets().values().append(spreadsheetId=sid, range="Queue!A:D", valueInputOption="RAW",
                                      insertDataOption="INSERT_ROWS",
                                      body={"values": [[image(pick), caption, pick["title"], pick["id"]]]}).execute()
state["posted"].append(pick["id"])
json.dump(state, open("ig_state.json", "w"), indent=1)
print("Instagram queue (Zapier) me gaya:", pick["title"])
