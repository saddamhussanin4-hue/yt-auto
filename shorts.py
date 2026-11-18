"""YouTube Shorts from already-uploaded course videos.
Each run: pick a video from the Uploaded Drive folder, let Gemini choose the best
self-contained 30-55s moments from its audio, cut one into a 1080x1920 vertical
clip with a hook caption, and upload it as a Short. Progress is kept in shorts_state.json.
"""
import os, re, sys, json, time, base64, subprocess, requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

E = os.environ
SHORTS_PER_VIDEO = int(E.get("SHORTS_PER_VIDEO", "3"))
FONT = "fonts/Poppins-ExtraBold.ttf"
creds = Credentials(None, refresh_token=E["REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                    client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"],
                    scopes=["https://www.googleapis.com/auth/drive", "https://www.googleapis.com/auth/youtube"])
drive = build("drive", "v3", credentials=creds)
yt = build("youtube", "v3", credentials=creds)

try:
    state = json.load(open("shorts_state.json"))
except Exception:
    state = {}
def save():
    json.dump(state, open("shorts_state.json", "w"), indent=1, sort_keys=True)

def scrub(t):
    t = re.sub(r"(?i)@?ahm7tech", "", t)
    t = re.sub(r"(?<![\w#])@\w+", "", t)
    t = re.sub(r"\s*[—–]\s*", ", ", t)
    return re.sub(r"[<>]", "", re.sub(r"[ \t]{2,}", " ", t)).strip()

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-1500:])
        raise RuntimeError("command failed: " + " ".join(cmd[:3]))
    return r.stdout

# 1. Pick a source video (oldest first) that still needs Shorts
files, token = [], None
while True:
    res = drive.files().list(q=f"'{E['UPLOADED_FOLDER_ID']}' in parents and trashed=false and mimeType contains 'video/'",
                             orderBy="name", pageSize=100, pageToken=token, fields="nextPageToken,files(id,name)").execute()
    files += res.get("files", [])
    token = res.get("nextPageToken")
    if not token:
        break
src = next((f for f in files if len(state.get(f["id"], {}).get("done", [])) < SHORTS_PER_VIDEO
            and not state.get(f["id"], {}).get("skip")), None)
if not src:
    print("Koi nayi source video nahi. Shorts ke liye video Uploaded folder me aane ka intezar.")
    sys.exit(0)
entry = state.setdefault(src["id"], {"name": src["name"], "done": [], "segments": []})
print("Source:", src["name"])

with open("/tmp/src", "wb") as fh:
    dl = MediaIoBaseDownload(fh, drive.files().get_media(fileId=src["id"]), chunksize=50 * 1024 * 1024)
    done = False
    while not done:
        _, done = dl.next_chunk()
duration = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "/tmp/src"]).strip())
print("Duration:", round(duration), "s")

# 2. Ask Gemini for the best moments (once per source video)
def pick_models():
    r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                     params={"key": E["GEMINI_API_KEY"], "pageSize": 200}, timeout=30)
    r.raise_for_status()
    bad = ("image", "tts", "live", "embedding", "robotics", "computer", "thinking", "exp", "learnlm", "gemma", "omni")
    names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m["name"]
             and not any(b in m["name"] for b in bad)]
    names.sort(key=lambda n: ("preview" in n, "lite" in n, [-ord(c) for c in n]))
    return names[:4]

if not entry["segments"]:
    limit = min(duration, 50 * 60)
    run(["ffmpeg", "-y", "-v", "error", "-i", "/tmp/src", "-t", str(limit), "-vn", "-ac", "1", "-ar", "16000",
         "-b:a", "24k", "/tmp/audio.mp3"])
    audio = base64.b64encode(open("/tmp/audio.mp3", "rb").read()).decode()
    prompt = (
        f"This is the audio of a video editing course lesson ({E.get('COURSE_NAME','')}). "
        f"Find the {SHORTS_PER_VIDEO + 2} best moments for YouTube Shorts: each must be a self-contained useful tip "
        "that makes sense without context, 30 to 55 seconds long, starting at the beginning of a sentence. "
        f"Timestamps in seconds must be within 0 and {int(limit)}. Never mention any @handle or channel name. "
        "Return JSON: {\"segments\": [{\"start\": number, \"end\": number, \"hook\": \"max 5 words, punchy, for on-screen text\", "
        "\"title\": \"max 70 chars, curiosity driven, ends with #Shorts\", \"description\": \"2 sentences plus 4 hashtags\"}]}"
    )
    last = None
    for attempt in range(4):
        for model in pick_models():
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  params={"key": E["GEMINI_API_KEY"]}, timeout=300,
                                  json={"contents": [{"parts": [{"inline_data": {"mime_type": "audio/mp3", "data": audio}},
                                                                {"text": prompt}]}],
                                        "generationConfig": {"responseMimeType": "application/json"}})
                r.raise_for_status()
                segs = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])["segments"]
                good = []
                for s in segs:
                    a, b = float(s["start"]), float(s["end"])
                    if 0 <= a < b <= limit and 20 <= b - a <= 59:
                        good.append({"start": a, "end": b, "hook": scrub(s.get("hook", ""))[:40],
                                     "title": scrub(s.get("title", ""))[:95], "description": scrub(s.get("description", ""))[:900]})
                if good:
                    entry["segments"] = good
                    print("Gemini model:", model, "| segments:", len(good))
                    break
                last = Exception("no valid segments")
            except Exception as e:
                last = e
                print("Model fail:", model, str(e)[:150])
        if entry["segments"]:
            break
        time.sleep(30 * (attempt + 1))
    if not entry["segments"]:
        print("::warning::AI fail, agle run me dobara:", str(last)[:200])
        sys.exit(0)
    save()

seg_i = next((i for i in range(len(entry["segments"])) if i not in entry["done"]), None)
if seg_i is None or len(entry["done"]) >= SHORTS_PER_VIDEO:
    entry["skip"] = True
    save()
    print("Is video ke segments khatam, agle run me agli video.")
    sys.exit(0)
seg = entry["segments"][seg_i]
print("Segment:", seg)

# 3. Vertical clip: blurred background + full-width foreground + hook text on top
hook = seg["hook"].upper().replace("'", "").replace(":", "").replace("%", " percent").replace("\\", "")
from PIL import ImageFont
def width(t, size):
    return ImageFont.truetype(FONT, size).getlength(t)
lines, size = [hook], 78
if width(hook, size) > 960:
    words = hook.split()
    best = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:])))) if len(words) > 1 else 1
    lines = [" ".join(words[:best]), " ".join(words[best:])] if len(words) > 1 else [hook]
while size > 40 and max(width(l, size) for l in lines) > 960:
    size -= 4
text_filters = ""
for i, l in enumerate(lines):
    text_filters += (f"drawtext=fontfile={FONT}:text='{l}':fontsize={size}:fontcolor=white:borderw=6:bordercolor=black:"
                     f"x=(w-text_w)/2:y={230 + i * int(size * 1.25)},")
vf = (
    "[0:v]split=2[a][b];"
    "[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:2,eq=brightness=-0.15[bg];"
    "[b]scale=1080:-2[fg];"
    "[bg][fg]overlay=(W-w)/2:(H-h)/2,"
    + text_filters +
    f"drawtext=fontfile={FONT}:text='FULL COURSE ON CHANNEL':fontsize=40:fontcolor=0xFFD60A:borderw=4:bordercolor=black:"
    "x=(w-text_w)/2:y=h-330"
)
run(["ffmpeg", "-y", "-v", "error", "-ss", str(seg["start"]), "-i", "/tmp/src", "-t", str(seg["end"] - seg["start"]),
     "-filter_complex", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
     "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "/tmp/short.mp4"])

# 4. Upload as a Short
title = seg["title"] if "#shorts" in seg["title"].lower() else (seg["title"][:86] + " #Shorts")
body = {"snippet": {"title": title, "description": seg["description"] + "\n\nFull course playlist on the channel.",
                    "tags": ["shorts", "davinci resolve", "video editing"], "categoryId": "27"},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
req = yt.videos().insert(part="snippet,status", body=body,
                         media_body=MediaFileUpload("/tmp/short.mp4", chunksize=-1, resumable=True))
resp = None
while resp is None:
    _, resp = req.next_chunk()
print("Short uploaded:", resp["id"], "|", title)
entry["done"].append(seg_i)
save()

# 5. Same clip as a Facebook Reel on the Paisa Smart page (optional)
if E.get("FB_PAGE_TOKEN") and E.get("FB_PAGE_ID"):
    try:
        tok, pid = E["FB_PAGE_TOKEN"], E["FB_PAGE_ID"]
        g = "https://graph.facebook.com/v21.0"
        st = requests.post(f"{g}/{pid}/video_reels", timeout=60,
                           data={"upload_phase": "start", "access_token": tok}).json()
        vid_id = st["video_id"]
        data = open("/tmp/short.mp4", "rb").read()
        up = requests.post(st.get("upload_url", f"https://rupload.facebook.com/video-upload/v21.0/{vid_id}"),
                           headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(len(data))},
                           data=data, timeout=300)
        up.raise_for_status()
        desc = seg["title"].replace("#Shorts", "").strip() + "\n\n" + seg["description"]
        fin = requests.post(f"{g}/{pid}/video_reels", timeout=60, data={
            "upload_phase": "finish", "video_id": vid_id, "video_state": "PUBLISHED",
            "description": desc[:2000], "access_token": tok})
        print("Facebook Reel:", fin.status_code, fin.text[:200])
    except Exception as e:
        print("Facebook Reel fail (YouTube Short theek hai):", str(e)[:200])
