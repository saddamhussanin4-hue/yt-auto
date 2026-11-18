"""Adds AI chapters (timestamps) to course videos and posts one helpful comment.
Gemini watches the public YouTube video directly, so nothing is downloaded.
Progress is kept in chapters_state.json. Shorts and videos that already have chapters are skipped.
"""
import os, re, json, time, requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

E = os.environ
PER_RUN = int(E.get("CHAPTERS_PER_RUN", "2"))
KEYS = [E[k] for k in ["GEMINI_API_KEY"] + [f"GEMINI_API_KEY_{i}" for i in range(2, 6)] if E.get(k)]
creds = Credentials(None, refresh_token=E["REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                    client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"])
yt = build("youtube", "v3", credentials=creds)

try:
    state = json.load(open("chapters_state.json"))
except Exception:
    state = {}
def save():
    json.dump(state, open("chapters_state.json", "w"), indent=1, sort_keys=True)

def secs(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (3600, 60, 1))) if m else 0

def stamp(s):
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"

def scrub(t):
    t = re.sub(r"(?i)@?ahm7tech", "", t)
    t = re.sub(r"(?<![\w#])@\w+", "", t)
    t = re.sub(r"\s*[—–]\s*", ", ", t)
    return re.sub(r"[<>]", "", re.sub(r"[ \t]{2,}", " ", t)).strip()

def models():
    r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                     params={"key": KEYS[0], "pageSize": 200}, timeout=30)
    r.raise_for_status()
    bad = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "thinking", "exp", "learnlm", "gemma", "omni")
    names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m["name"]
             and not any(b in m["name"] for b in bad)]
    names.sort(key=lambda n: ("preview" in n, "lite" in n, [-ord(c) for c in n]))
    return names[:6]

# 1. Candidate videos: latest 50 uploads, long ones, not done yet
ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
ids, token = [], None
while len(ids) < 200:
    res = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, pageToken=token).execute()
    ids += [i["contentDetails"]["videoId"] for i in res.get("items", [])]
    token = res.get("nextPageToken")
    if not token:
        break
todo = []
for i in range(0, len(ids), 50):
    for v in yt.videos().list(part="snippet,contentDetails,status", id=",".join(ids[i:i + 50])).execute().get("items", []):
        s = state.get(v["id"], {})
        if s.get("done") or s.get("fails", 0) >= 3:
            continue
        if secs(v["contentDetails"]["duration"]) < 240 or v["status"].get("privacyStatus") != "public":
            continue
        if re.search(r"(?m)^\s*0?0:00\b", v["snippet"].get("description", "")):
            state[v["id"]] = {"done": True, "note": "already had chapters"}
            continue
        todo.append(v)
todo = list(reversed(todo))[:PER_RUN]   # oldest first, so the course reads in order
print("Videos this run:", len(todo))

PROMPT = ("Watch this course lesson video. Create YouTube chapters for it: 4 to 12 chapters, the first one MUST start at 0 seconds, "
          "each at least 30 seconds apart, titles max 45 characters, in the language the video uses for its slides/UI (English if unsure). "
          "Also write one friendly YouTube comment from the channel (max 300 chars) that summarises the 2 most useful takeaways "
          "and asks viewers a question. Never mention any @handle or channel name. "
          "Return JSON: {\"chapters\": [{\"start\": seconds_number, \"title\": string}], \"comment\": string}")

def ask(video_id, dur):
    last = None
    names = models()
    for attempt in range(3):
        for key in KEYS:
            for m in names:
                try:
                    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                      params={"key": key}, timeout=300,
                                      json={"contents": [{"parts": [
                                          {"file_data": {"file_uri": f"https://www.youtube.com/watch?v={video_id}"}},
                                          {"text": PROMPT}]}],
                                          "generationConfig": {"responseMimeType": "application/json",
                                                               "mediaResolution": "MEDIA_RESOLUTION_LOW"}})
                    r.raise_for_status()
                    d = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                    chs, seen = [], -30
                    for c in sorted(d.get("chapters", []), key=lambda c: float(c["start"])):
                        t = float(c["start"])
                        if 0 <= t < dur - 10 and t - seen >= 30 and scrub(str(c.get("title", ""))):
                            chs.append((t, scrub(str(c["title"]))[:60]))
                            seen = t
                    if chs and chs[0][0] != 0:
                        chs[0] = (0, chs[0][1])
                    if len(chs) >= 3:
                        print("Gemini:", m, "| key", KEYS.index(key) + 1)
                        return chs, scrub(str(d.get("comment", "")))[:500]
                    last = Exception("too few chapters")
                except Exception as e:
                    last = e
                    print("Model fail:", m, "key", KEYS.index(key) + 1, str(e)[:110])
        time.sleep(40 * (attempt + 1))
    raise last or Exception("no model")

for v in todo:
    vid, sn = v["id"], v["snippet"]
    dur = secs(v["contentDetails"]["duration"])
    print("---", vid, sn["title"][:70], f"({dur}s)")
    try:
        chs, comment = ask(vid, dur)
    except Exception as e:
        state.setdefault(vid, {})["fails"] = state.get(vid, {}).get("fails", 0) + 1
        save()
        print("::warning::Chapters fail, agle run me dobara:", str(e)[:200])
        continue
    block = "Chapters:\n" + "\n".join(f"{stamp(t)} {title}" for t, title in chs)
    desc = (block + "\n\n" + sn.get("description", "")).strip()[:4900]
    body = {"id": vid, "snippet": {"title": sn["title"], "description": desc,
                                    "categoryId": sn.get("categoryId", "27"), "tags": sn.get("tags", [])}}
    if sn.get("defaultLanguage"):
        body["snippet"]["defaultLanguage"] = sn["defaultLanguage"]
    try:
        yt.videos().update(part="snippet", body=body).execute(num_retries=3)
    except Exception as e:
        print("::warning::YouTube update fail, agle run me dobara:", str(e)[:200])
        continue
    print("Chapters added:", len(chs))
    state[vid] = {"done": True}
    save()
    if comment:
        try:
            yt.commentThreads().insert(part="snippet", body={"snippet": {"videoId": vid,
                "topLevelComment": {"snippet": {"textOriginal": comment}}}}).execute()
            print("Comment posted")
        except Exception as e:
            print("Comment fail (chapters theek hain):", str(e)[:200])
print("Done")
