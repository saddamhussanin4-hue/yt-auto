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
raw_name = re.sub(r"\.[^.]+$", "", f["name"])
mnum = re.match(r"\s*(\d+)", raw_name)
part_no = int(mnum.group(1)) if mnum else None
clean = raw_name
clean = re.sub(r"^\d+[\s_.-]*", "", clean).replace("_", " ").strip()
clean = re.sub(r"@\S+", "", clean)
clean = re.sub(r"(?i)ahm7tech", "", clean)
clean = re.sub(r"\s+", " ", clean).strip(" _-.")
if not clean:
    clean = f"Part {part_no}" if part_no else "Lecture"


# 2. AI metadata
def pick_models():
    key = E["GEMINI_API_KEY"]
    r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                     params={"key": key, "pageSize": 200}, timeout=30)
    r.raise_for_status()
    bad = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "thinking", "exp", "learnlm", "gemma", "omni")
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
        f"Video topic from file name: {clean} (if this is only a part number, write a generic title using the course name and part number). "
        "Never mention any @handle, username or channel name anywhere. Return JSON with keys: "
        "title (max 90 chars), description (150 to 250 words, end with 5 relevant hashtags), "
        "tags (array of max 10 short strings), thumb_text (2 to 3 word catchy topic for thumbnail, max 22 chars)."
    )
    import time
    last = None
    for attempt in range(5):
        try:
            models = pick_models()
        except Exception as e:
            models, last = [], e
        for model in models:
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
                print("Model fail:", model, str(e)[:120])
        wait = 20 * (attempt + 1)
        print(f"AI abhi busy hai, {wait}s baad dobara (try {attempt+1}/5)")
        time.sleep(wait)
    raise last or Exception("no model")

try:
    m = ai_meta()
    title = str(m["title"])
    desc = str(m["description"])
    tags = [str(t) for t in m.get("tags", [])][:10]
    thumb_text = str(m.get("thumb_text", "")).strip()
except Exception as e:
    print("::warning::AI 5 koshish ke baad bhi fail. Kharab title se bachne ke liye upload nahi kiya. Video folder me hi hai, agla slot dobara try karega:", str(e)[:200])
    sys.exit(0)

def scrub(t):
    t = re.sub(r"(?i)@?ahm7tech", "", t)
    t = re.sub(r"(?<![\w#])@\w+", "", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()

title = scrub(re.sub(r"[<>]", "", title))[:100] or clean[:100]
thumb_text = scrub(thumb_text)
desc = scrub(re.sub(r"[<>]", "", desc))[:4900]
tags = [x for x in (scrub(re.sub(r"[<>]", "", t)) for t in tags) if x]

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

# 5b. Thumbnail
try:
    if os.path.exists("template.png"):
        from thumbnail import make
        topic = (thumb_text or clean)[:30]
        make("template.png", "/tmp/thumb.jpg", part_no, topic)
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload("/tmp/thumb.jpg", mimetype="image/jpeg")).execute()
        print("Thumbnail set")
    else:
        print("template.png nahi mili, thumbnail skip")
except Exception as e:
    print("Thumbnail fail (video upload ho chuki hai):", e)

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
