import os, sys, re, json, requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

E = os.environ
creds = Credentials(
    None,
    refresh_token=E["REFRESH_TOKEN"],
    token_uri="https://oauth2.googleapis.com/token",
    client_id=E["CLIENT_ID"],
    client_secret=E["CLIENT_SECRET"],
    scopes=["https://www.googleapis.com/auth/drive", "https://www.googleapis.com/auth/youtube"],
)
drive = build("drive", "v3", credentials=creds)
yt = build("youtube", "v3", credentials=creds)

# 1. Agli video
res = drive.files().list(
    q=f"'{E['COURSES_FOLDER_ID']}' in parents and trashed=false and mimeType contains 'video/'",
    orderBy="name", pageSize=1, fields="files(id,name)",
).execute()
files = res.get("files", [])
if not files:
    print("Folder me koi video nahi bachi. Kaam khatam.")
    sys.exit(0)
f = files[0]
print("Uploading:", f["name"])
clean = re.sub(r"\.[^.]+$", "", f["name"])
clean = re.sub(r"^\d+[\s_.-]*", "", clean).replace("_", " ").strip()

# 2. AI metadata
def pick_models():
    key = E["GEMINI_API_KEY"]
    r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                     params={"key": key, "pageSize": 200}, timeout=30)
    r.raise_for_status()
    bad = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "thinking", "exp", "learnlm", "gemma")
    names = []
    for m in r.json().get("models", []):
        n = m["name"].split("/")[-1]
        if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in n and not any(b in n for b in bad):
            names.append(n)
    # stable (no preview) pehle, phir naya version pehle
    names.sort(key=lambda n: ("preview" in n, "lite" in n, [-ord(c) for c in n]))
    return names[:4]

def ai_meta():
    prompt = (
        f"You write YouTube metadata for a course video. Course: {E.get('COURSE_NAME','')}. "
        f"Video topic from file name: {clean}. Return JSON with keys: "
        "title (max 90 chars), description (150 to 250 words, end with 5 relevant hashtags), "
        "tags (array of max 10 short strings)."
    )
    last = None
    for model in pick_models():
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": E["GEMINI_API_KEY"]},
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"responseMimeType": "application/json"}},
                timeout=90,
            )
            r.raise_for_status()
            print("Gemini model:", model)
            return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            last = e
            print("Model fail:", model, e)
    raise last or Exception("no model")

try:
    m = ai_meta()
    title = str(m["title"])
    desc = str(m["description"])
    tags = [str(t) for t in m.get("tags", [])][:10]
except Exception as e:
    print("AI fail, fallback metadata:", e)
    title, desc, tags = clean, f"{E.get('COURSE_NAME','')} - {clean}", []

title = re.sub(r"[<>]", "", title)[:100] or clean[:100]
desc = re.sub(r"[<>]", "", desc)[:4900]
tags = [re.sub(r"[<>]", "", t) for t in tags]

# 3. Download
path = "/tmp/video"
with open(path, "wb") as fh:
    dl = MediaIoBaseDownload(fh, drive.files().get_media(fileId=f["id"]), chunksize=50 * 1024 * 1024)
    done = False
    while not done:
        _, done = dl.next_chunk()
print("Download done")

# 4. YouTube upload
body = {
    "snippet": {"title": title, "description": desc, "tags": tags, "categoryId": "27"},
    "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
}
req = yt.videos().insert(
    part="snippet,status", body=body,
    media_body=MediaFileUpload(path, chunksize=50 * 1024 * 1024, resumable=True),
)
resp = None
while resp is None:
    status, resp = req.next_chunk()
    if status:
        print(f"Upload {int(status.progress()*100)}%")
vid = resp["id"]
print("Uploaded:", vid, "| privacy:", resp.get("status", {}).get("privacyStatus"))

# 5. Move to Uploaded (pehle, taake duplicate upload na ho)
parents = drive.files().get(fileId=f["id"], fields="parents").execute().get("parents", [])
drive.files().update(
    fileId=f["id"], addParents=E["UPLOADED_FOLDER_ID"],
    removeParents=",".join(parents), fields="id",
).execute()
print("Moved to Uploaded")

# 6. Playlist
try:
    yt.playlistItems().insert(part="snippet", body={"snippet": {
        "playlistId": E["PLAYLIST_ID"],
        "resourceId": {"kind": "youtube#video", "videoId": vid},
    }}).execute()
    print("Added to playlist")
except Exception as e:
    print("Playlist add fail (video upload ho chuki hai):", e)
    try:
        pls = yt.playlists().list(part="snippet", mine=True, maxResults=50).execute()
        print("Is channel ki playlists (sahi ID PLAYLIST_ID me daalo):")
        for p in pls.get("items", []):
            print("  ", p["id"], "|", p["snippet"]["title"])
        if not pls.get("items"):
            print("   Is channel pe koi playlist nahi mili.")
    except Exception as e2:
        print("Playlists list fail:", e2)
