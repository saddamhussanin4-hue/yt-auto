"""One-time: add featured images to already published posts that have none."""
import os, re
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
import images

E = os.environ
creds = Credentials(None, refresh_token=E["BLOGGER_REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                    client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"])
blogger = build("blogger", "v3", credentials=creds)
drive = images.drive_client()
req = blogger.posts().list(blogId=E["BLOG_ID"], maxResults=100, status="LIVE")
while req is not None:
    res = req.execute()
    for p in res.get("items", []):
        if "<img" in p.get("content", ""):
            continue
        label = (p.get("labels") or ["Personal Finance"])[0]
        path = images.make_image(p["title"], label)
        url = images.host_on_drive(drive, path, f"post-{p['id']}.jpg")
        blogger.posts().patch(blogId=E["BLOG_ID"], postId=p["id"],
                              body={"content": images.image_html(url, p["title"]) + p["content"]}).execute()
        print("Image added:", p["title"])
    req = blogger.posts().list_next(req, res)
